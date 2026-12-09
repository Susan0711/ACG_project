#pragma once
#include "scene/environment.h"
#include "core/sampling.h"
#include <limits>
#include <memory>

struct PointLight { Vec3 position, intensity; double softening_radius = 0; };
struct AreaLight { Vec3 origin, u, v, radiance; };

struct LightSample {
    Vec3 direction{}, radiance{};
    double distance = 0, pdf = 0;
    bool delta = false;
};

struct BackgroundLight {
    Vec3 radiance;
    double pdf;
    bool sampled_directly;
};

class Lighting {
public:
    Vec3 background{};
    std::shared_ptr<const Environment> hdr;
    std::vector<PointLight> points;
    const std::vector<AreaLight>& areas() const { return areas_; }

    BackgroundLight escape(Vec3 direction) const;
    double emitter_pdf(int light_id, Vec3 from, Vec3 to) const;

    template<class Visitor>
    void sample_each(Vec3 from, Sampler& rng, Visitor visit) const;

private:
    friend struct World;  // Only World::add_area may register an intersectable emitter.
    std::vector<AreaLight> areas_;
    static LightSample sample(const PointLight&, Vec3 from);
    static LightSample sample(const AreaLight&, Vec3 from, Sampler&);
};
