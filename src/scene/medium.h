#pragma once
#include "accel/bvh_sah.h"
#include "core/sampling.h"
#include "common/cloud.h"
#include <optional>
#include <vector>

struct MediumSegmentSample {
    Vec3 radiance{};  // Integrated emission up to the segment endpoint.
    std::optional<Vec3> collision;
    Vec3 absorption{1,1,1};
};

enum class DensityProfile { homogeneous, height_linear };

struct Medium {
    AABB bounds{};
    double density = 0;
    double albedo = 0;
    Vec3 emission{};  // Emitted radiance per unit optical depth.
    DensityProfile profile = DensityProfile::homogeneous;
    double density_top = 0;  // Used only by height_linear; density is the bottom value.
    std::vector<DensityPuff<Vec3,double>> puffs;
    Vec3 absorption{};  // Channel-wise pure absorption per scene unit.
    Vec3 absorption_cavity_center{};
    double absorption_cavity_radius = 0;

    double density_at(Vec3 position) const;
    double optical_depth(const Ray&, double t_max) const;
    double transmittance(const Ray&, double t_max) const;
    Vec3 absorption_transmittance(const Ray&, double t_max) const;
    MediumSegmentSample sample_segment(const Ray&, double t_max, Sampler&) const;
};
