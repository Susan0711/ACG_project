#include "materials/material.h"
#include "materials/fresnel.h"
#include "materials/ggx_energy.h"
#include <algorithm>
#include <stdexcept>

namespace {
double cosine_pdf(Vec3 normal, Vec3 direction) {
    return std::max(0.0, normal.dot(direction)) / pi;
}

Vec3 direction_about(Vec3 normal, double sine, double cosine, double azimuth) {
    const Vec3 axis = std::abs(normal.x) > 0.9 ? Vec3{0, 1, 0} : Vec3{1, 0, 0};
    const Vec3 tangent = axis.cross(normal).normalized();
    const Vec3 bitangent = normal.cross(tangent);
    return (tangent * (sine * std::cos(azimuth)) + bitangent * (sine * std::sin(azimuth))
            + normal * cosine).normalized();
}

Vec3 sample_cosine(Vec3 normal, Sampler& rng) {
    const double u = rng.next();
    return direction_about(normal, std::sqrt(u), std::sqrt(1 - u), 2 * pi * rng.next());
}

Vec3 diffuse_weight(const Material& material, const HitRecord& hit, double cosine) {
    const Vec3 albedo = material.albedo(hit.uv, hit.albedo_lod);
    if (material.toon_bands == 0) return albedo;
    if (cosine <= 0) return {};
    const double intervals = material.toon_bands - 1;
    const double band = std::round(std::min(cosine, 1.0) * intervals) / intervals;
    // Multiplying f by cosine in direct lighting recovers the band. With PDF = cosine/pi,
    // this same albedo-scaled ratio is the weight of a sampled bounce.
    return albedo * (band / cosine);
}

double ggx_alpha(const Material& material, UV uv) {
    const double roughness = material.roughness_at(uv);
    return std::max(0.001, roughness * roughness);
}

double specular_probability(const Material& material, double view_cosine, UV uv) {
    return ggx::specular_probability(material.metallic,material.roughness_at(uv),view_cosine);
}

Vec3 sample_ggx(Vec3 incident, Vec3 normal, double alpha, Sampler& rng) {
    const double u = rng.next();
    const double slope = alpha * std::sqrt(u / (1 - u));
    const double cosine = 1 / std::sqrt(1 + slope * slope);
    const Vec3 half = direction_about(normal, slope * cosine, cosine, 2 * pi * rng.next());
    return (incident - half * (2 * incident.dot(half))).normalized();
}

BSDFEvaluation evaluate_principled(const Material& material, Vec3 view, const HitRecord& hit, Vec3 light) {
    const Vec3 normal = hit.normal;
    const Vec3 geometric = hit.front_face ? hit.outward_normal : hit.outward_normal * -1;
    const double nv = normal.dot(view), nl = normal.dot(light);
    if (nv <= 0 || nl <= 0 || geometric.dot(light) <= 0) return {};

    const Vec3 half = (view + light).normalized();
    const double nh = std::clamp(normal.dot(half), 0.0, 1.0);
    const double vh = std::clamp(view.dot(half), 0.0, 1.0);
    if (vh == 0) return {};
    const double alpha = ggx_alpha(material, hit.uv), a2 = alpha * alpha;
    const double denominator = (1 - nh) * (1 + nh) + a2 * nh * nh;
    const double distribution = a2 / (pi * denominator * denominator);
    // Height-correlated Smith masking/shadowing divided by 4 (n.v) (n.l).
    const double visibility = 0.5 / (nl * std::sqrt(a2 + (1 - a2) * nv * nv)
                                    + nv * std::sqrt(a2 + (1 - a2) * nl * nl));

    const Vec3 base = material.albedo(hit.uv, hit.albedo_lod);
    const double dielectric = 1 - material.metallic;
    const Vec3 f0 = Vec3{0.04, 0.04, 0.04} * dielectric + base * material.metallic;
    const double grazing = std::pow(1 - vh, 5);
    const Vec3 fresnel_rgb = f0 + (Vec3{1, 1, 1} - f0) * grazing;
    const Vec3 diffuse = base * (dielectric * 0.96 * (1 - grazing) / pi);
    Vec3 multiple{};
    if (material.metallic > 0) {
        const auto ev = ggx::energy(material.roughness_at(hit.uv),nv);
        const auto el = ggx::energy(material.roughness_at(hit.uv),nl);
        multiple = Vec3{ggx::multiscatter(base.x,ev,el),ggx::multiscatter(base.y,ev,el),
                        ggx::multiscatter(base.z,ev,el)} * material.metallic;
    }
    const double p_spec = specular_probability(material,nv,hit.uv);
    // Sampling GGX half vectors with density D(h) (n.h) induces this reflection PDF.
    const double specular_pdf = distribution * nh / (4 * vh);
    return {diffuse + fresnel_rgb * (distribution * visibility) + multiple,
            (1 - p_spec) * cosine_pdf(normal, light) + p_spec * specular_pdf};
}

double coat_probability(const Material& m) { return 0.5 * m.coat_weight; }

BSDFEvaluation evaluate_coated(const Material& m, Vec3 view, const HitRecord& hit, Vec3 light) {
    const auto base = evaluate_principled(m, view, hit, light);
    if (m.coat_weight == 0) return base;
    const Vec3 n = hit.normal;
    const double nv = n.dot(view), nl = n.dot(light);
    const Vec3 geometric = hit.front_face ? hit.outward_normal : hit.outward_normal * -1;
    if (nv <= 0 || nl <= 0 || geometric.dot(light) <= 0) return {};

    const Vec3 half = (view + light).normalized();
    const double nh = std::clamp(n.dot(half), 0.0, 1.0);
    const double vh = std::clamp(view.dot(half), 0.0, 1.0);
    if (vh == 0) return {};
    const double alpha = std::max(0.001, m.coat_roughness * m.coat_roughness), a2 = alpha * alpha;
    const double denom = (1 - nh) * (1 + nh) + a2 * nh * nh;
    const double distribution = a2 / (pi * denom * denom);
    const double visibility = 0.5 / (nl * std::sqrt(a2 + (1 - a2) * nv * nv)
                                    + nv * std::sqrt(a2 + (1 - a2) * nl * nl));
    const double coat = fresnel(vh, 1, m.coat_ior) * distribution * visibility;
    const double transmission = (1 - fresnel(nv, 1, m.coat_ior)) * (1 - fresnel(nl, 1, m.coat_ior));
    // Approximate a flat absorbing film. Refracted cosines set the path length;
    // the substrate BRDF is evaluated in external directions (no refraction Jacobian
    // or internal multiple reflections). Coat and base share the shading normal.
    const auto internal_cosine = [&](double cosine) {
        return std::sqrt(std::max(1e-12, 1 - (1 - cosine * cosine) / (m.coat_ior * m.coat_ior)));
    };
    const double distance = m.coat_thickness * (1 / internal_cosine(nv) + 1 / internal_cosine(nl));
    const auto attenuation = [&](double sigma) {
        return sigma == 0 ? 1.0 : std::exp(-sigma * distance);
    };
    const Vec3 absorption{attenuation(m.coat_absorption.x), attenuation(m.coat_absorption.y),
                          attenuation(m.coat_absorption.z)};
    const Vec3 base_scale = Vec3{1, 1, 1} * (1 - m.coat_weight)
                            + absorption * (m.coat_weight * transmission);
    const double q = coat_probability(m);
    return {Vec3{coat, coat, coat} * m.coat_weight + multiply(base.value, base_scale),
            q * distribution * nh / (4 * vh) + (1 - q) * base.pdf};
}
}

BSDFEvaluation evaluate_bsdf(const Material& material, const Ray& incident, const HitRecord& hit, Vec3 direction) {
    if (material.kind == Kind::coated)
        return evaluate_coated(material, incident.direction.normalized() * -1, hit, direction);
    if (material.kind == Kind::principled)
        return evaluate_principled(material, incident.direction.normalized() * -1, hit, direction);
    if (!material.has_continuous_bsdf()) return {};
    const auto geometric = hit.front_face ? hit.outward_normal : hit.outward_normal * -1;
    if (geometric.dot(direction) <= 0) return {};
    const double cosine = std::max(0.0, hit.normal.dot(direction));
    if (cosine == 0) return {};
    return {diffuse_weight(material, hit, cosine) * (1.0 / pi), cosine / pi};
}
double fresnel(double c,double ei,double et) {
    return dielectric_fresnel(c, ei, et);
}
double Material::interaction_alpha(const HitRecord& hit, const Ray& ray, Wavelength band) const {
    if (is_null_interface(band)) return 0;
    const double coverage = alpha(hit.uv);
    if (kind != Kind::thin_glass) return coverage;
    const double cosine = std::abs(hit.outward_normal.dot(ray.direction.normalized()));
    return coverage * thin_glass_reflectance(cosine, ior);
}
double Material::ior_at(Wavelength band) const {
    if (cauchy_b == 0 || band == Wavelength::green) return ior;
    const double lambda = static_cast<int>(band) * 0.001;
    constexpr double reference = 0.55;
    return ior + cauchy_b * (1 / (lambda * lambda) - 1 / (reference * reference));
}

BSDFSample sample_bsdf(const Material& m,const Ray& ray,const HitRecord& h,Sampler& rng, Wavelength band) {
    Vec3 d=ray.direction.normalized(),n=h.normal;
    if (m.kind == Kind::coated) {
        Material base = m;
        base.kind = Kind::principled;
        if (m.coat_weight == 0) return sample_bsdf(base, ray, h, rng, band);
        const Vec3 wi = rng.next() < coat_probability(m)
            ? sample_ggx(d, n, std::max(0.001, m.coat_roughness * m.coat_roughness), rng)
            : sample_bsdf(base, ray, h, rng, band).direction;
        const auto bsdf = evaluate_coated(m, d * -1, h, wi);
        if (bsdf.pdf <= 0) return {wi, {}, 0, false};
        return {wi, bsdf.value * (n.dot(wi) / bsdf.pdf), bsdf.pdf, false};
    }
    if(m.kind==Kind::diffuse) {
        Vec3 wi = sample_cosine(n, rng);
        const auto geometric = h.front_face ? h.outward_normal : h.outward_normal * -1;
        if (geometric.dot(wi) <= 0) return {wi, {}, 0, false};
        const double cosine = std::max(0.0, n.dot(wi));
        return {wi, diffuse_weight(m, h, cosine), cosine / pi, false};
    }
    if (m.kind == Kind::principled) {
        Vec3 wi;
        if (rng.next() < specular_probability(m,-n.dot(d),h.uv)) {
            wi = sample_ggx(d, n, ggx_alpha(m, h.uv), rng);
        } else {
            wi = sample_cosine(n, rng);
        }
        const auto bsdf = evaluate_principled(m, d * -1, h, wi);
        if (bsdf.pdf <= 0) return {wi, {}, 0, false};
        return {wi, bsdf.value * (n.dot(wi) / bsdf.pdf), bsdf.pdf, false};
    }
    // Straight-through thin-glass paths already continued at the coverage test.
    if (m.kind == Kind::thin_glass) n = h.outward_normal;
    Vec3 reflection=(d-n*(2*d.dot(n))).normalized();
    if(m.kind==Kind::mirror || m.kind==Kind::thin_glass)return {reflection,m.color,1,true};
    if(m.kind==Kind::glass) {
        const double index = m.ior_at(band);
        const double ei = h.front_face ? 1 : index, et = h.front_face ? index : 1;
        const double eta = ei / et, c = std::clamp(-d.dot(n), 0.0, 1.0), f = fresnel(c, ei, et);
        if(rng.next()<f)return {reflection,{1,1,1},f,true};
        Vec3 perpendicular=(d+n*c)*eta;
        Vec3 transmission=(perpendicular-n*std::sqrt(std::max(0.0,1-perpendicular.dot(perpendicular)))).normalized();
        return {transmission,Vec3{1,1,1}*(eta*eta),1-f,true};
    }
    return {{0,0,0},{0,0,0},0,false};
}
double Material::alpha(UV uv) const {
    if(kind==Kind::emissive && (opacity!=1 || opacity_map))
        throw std::runtime_error("Emissive alpha is unsupported");
    double value=opacity*(opacity_map?opacity_map->value(uv).x:1);
    if(!std::isfinite(value) || value<0 || value>1)
        throw std::runtime_error("Opacity must be linear coverage in [0,1]");
    return value;
}
