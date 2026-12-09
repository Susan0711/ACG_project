#include "cpu/medium.h"
#include <algorithm>
#include <cmath>

namespace {
struct Segment {
    double enter = 0, speed = 0, length = 0;
};

Segment fog_segment(const AABB& bounds, const Ray& ray, double t_max) {
    double enter = 0, exit = t_max;
    if (!bounds.clip_interval(ray, enter, exit) || exit <= enter) return {};
    const double speed = std::sqrt(ray.direction.dot(ray.direction));
    if (speed == 0) return {};
    return {enter, speed, (exit - enter) * speed};
}
}

double Medium::density_at(Vec3 p) const {
    if (p.x < bounds.lo.x || p.x > bounds.hi.x || p.y < bounds.lo.y || p.y > bounds.hi.y
        || p.z < bounds.lo.z || p.z > bounds.hi.z) return 0;
    double result = density;
    if (profile == DensityProfile::height_linear) {
        const double h = std::clamp((p.y - bounds.lo.y) / (bounds.hi.y - bounds.lo.y), 0.0, 1.0);
        result = density * (1 - h) + density_top * h;
    }
    for (const auto& puff : puffs) result += puff_density(puff, p);
    return result;
}

namespace {
// Evaluate only height here: slab clipping can place an endpoint a few ULPs
// beyond a box face, which must not turn its limiting density into vacuum.
double endpoint_density(const Medium& medium, const Ray& ray, double t) {
    if (medium.profile == DensityProfile::homogeneous) return medium.density;
    const double h = std::clamp((ray.at(t).y - medium.bounds.lo.y)
                               / (medium.bounds.hi.y - medium.bounds.lo.y), 0.0, 1.0);
    return medium.density * (1 - h) + medium.density_top * h;
}

double depth_through(const Medium& medium, const Ray& ray, const Segment& segment, double end) {
    const double a = endpoint_density(medium, ray, segment.enter);
    const double b = endpoint_density(medium, ray, end);
    double depth = (a * 0.5 + b * 0.5) * (end - segment.enter) * segment.speed;
    for (const auto& puff : medium.puffs)
        depth += puff_depth(puff, ray.origin, ray.direction, segment.enter, end, segment.speed);
    return depth;
}
}

double Medium::optical_depth(const Ray& ray, double t_max) const {
    if (puffs.empty() && density == 0 && (profile == DensityProfile::homogeneous || density_top == 0)) return 0;
    const Segment segment = fog_segment(bounds, ray, t_max);
    if (segment.length == 0) return 0;
    if (!puffs.empty()) return depth_through(*this, ray, segment, segment.enter + segment.length / segment.speed);
    const double a = endpoint_density(*this, ray, segment.enter);
    const double b = endpoint_density(*this, ray, segment.enter + segment.length / segment.speed);
    return (a * 0.5 + b * 0.5) * segment.length;
}

Vec3 Medium::absorption_transmittance(const Ray& ray, double t_max) const {
    if (absorption.x == 0 && absorption.y == 0 && absorption.z == 0) return {1,1,1};
    const Segment segment = fog_segment(bounds, ray, t_max);
    const double length = std::max(0.0, segment.length - cavity_length(absorption_cavity_center,
        absorption_cavity_radius, ray.origin, ray.direction, segment.enter, segment.speed, segment.length));
    return {std::exp(-absorption.x * length), std::exp(-absorption.y * length), std::exp(-absorption.z * length)};
}

double Medium::transmittance(const Ray& ray, double t_max) const {
    return std::exp(-optical_depth(ray, t_max));
}

MediumSegmentSample Medium::sample_segment(const Ray& ray, double t_max, Sampler& rng) const {
    MediumSegmentSample sample;
    if (puffs.empty() && density == 0 && (profile == DensityProfile::homogeneous || density_top == 0)) {
        sample.absorption = absorption_transmittance(ray, t_max);
        return sample;
    }
    const Segment segment = fog_segment(bounds, ray, t_max);
    if (segment.length == 0) return sample;
    const double a = endpoint_density(*this, ray, segment.enter);
    const double b = endpoint_density(*this, ray, segment.enter + segment.length / segment.speed);
    const double end = segment.enter + segment.length / segment.speed;
    const double tau = puffs.empty() ? (a * 0.5 + b * 0.5) * segment.length : depth_through(*this, ray, segment, end);
    if (tau == 0) return sample;
    // Integrate the full clipped segment; free flight below samples only the scattering term.
    if (emission.x != 0 || emission.y != 0 || emission.z != 0)
        sample.radiance = emission * (-std::expm1(-tau));
    const double sampled_tau = -std::log1p(-rng.next());
    if (!puffs.empty()) {
        if (sampled_tau < tau) {
            double lo = segment.enter, hi = end;
            for (int step = 0; step < 20; ++step) {
                const double middle = (lo + hi) * 0.5;
                if (depth_through(*this, ray, segment, middle) < sampled_tau) lo = middle;
                else hi = middle;
            }
            const double time = (lo + hi) * 0.5;
            const Vec3 position = ray.at(time);
            sample.collision = position;
            double total_density = endpoint_density(*this, ray, time);
            Vec3 light{};
            for (const auto& puff : puffs) {
                const double local_density = puff_density(puff, position);
                total_density += local_density;
                light = light + puff.glow * local_density;
            }
            // A collision is drawn with density T(t) * extinction(t).
            // Dividing local emissivity by extinction estimates its line integral.
            if (total_density > 0) sample.radiance = sample.radiance + light * (1 / total_density);
        }
    } else if (a == b) {
        // Preserve the homogeneous free-flight calculation and its random stream.
        const double free_path = sampled_tau / a;
        if (free_path < segment.length)
            sample.collision = ray.at(segment.enter + free_path / segment.speed);
    } else if (sampled_tau < tau) {
        // Invert a*s + (b-a)*s*s/(2*L). Scale by the maximum density
        // and rationalize the quadratic root to avoid cancellation near a=b.
        const double scale = std::max(a, b);
        const double start = a / scale, change = b / scale - start;
        const double q = (sampled_tau / scale) / segment.length;
        const double denominator = start + std::sqrt(std::max(0.0, start * start + 2 * change * q));
        const double fraction = sampled_tau == 0 ? 0 : std::clamp(2 * q / denominator, 0.0, 1.0);
        sample.collision = ray.at(segment.enter + fraction * segment.length / segment.speed);
    }
    return sample;
}

Vec3 sample_isotropic_direction(Sampler& rng) {
    const double y = 1 - 2 * rng.next();
    const double azimuth = 2 * pi * rng.next();
    const double radius = std::sqrt((1 - y) * (1 + y));
    return {radius * std::cos(azimuth), y, radius * std::sin(azimuth)};
}
