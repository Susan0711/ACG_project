#pragma once
#include "scene/lights.h"

// Each light is sampled once. A delta light reports probability mass 1.
template<class Visitor>
void Lighting::sample_each(Vec3 from, Sampler& rng, Visitor visit) const {
    for (const auto& point : points) visit(sample(point, from));
    for (const auto& area : areas_) visit(sample(area, from, rng));
    if (hdr) {
        const double select = rng.next(), azimuth = rng.next(), elevation = rng.next();
        const auto s = hdr->sample(select, azimuth, elevation);
        visit(LightSample{s.direction, s.radiance, std::numeric_limits<double>::infinity(), s.pdf, false});
    }
}
