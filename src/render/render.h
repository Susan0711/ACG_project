#pragma once
#include "acceleration/bvh.h"
#include "world.h"
#include <optional>

struct ShadowSegment { Ray ray; double distance; };

enum class Acceleration { linear, bvh };

// Own the geometry and its index together for the lifetime of a render.
class RenderScene {
public:
    explicit RenderScene(World world, Acceleration backend = Acceleration::bvh, BVHSplit split = BVHSplit::median);
    const Camera& camera() const { return world_.camera; }
    bool uses_mipmaps() const { return has_mipmaps_; }
    bool uses_dispersion() const { return has_dispersion_; }
    const Lighting& lights() const { return world_.lights; }
    const Medium& medium() const { return world_.medium; }
    const Material& material(const HitRecord& hit) const { return world_.materials.at(hit.material_id); }
    const std::vector<Material>& materials() const { return world_.materials; }
    bool intersect(const Ray&, double minimum, double maximum, HitRecord&) const;
    void apply_surface_maps(const Ray&, HitRecord&) const;
    const Scene& geometry() const { return world_.scene; }
    const BVH& bvh() const { return bvh_.value(); }
    ShadowSegment shadow_segment(const HitRecord&, const LightSample&) const;
    double visibility(const HitRecord&, const LightSample&, Wavelength band = Wavelength::green) const;
    double shadow_transmittance(Ray, double t_max, Wavelength band = Wavelength::green) const;
    double visibility_to_light(const Ray& shadow, double distance, Wavelength band = Wavelength::green) const;

private:
    bool intersect_geometry(const Ray&, double minimum, double maximum, HitRecord&) const;
    double surface_transmittance(const Ray&, double t_max, Wavelength band) const;
    World world_;
    std::optional<BVH> bvh_;
    bool has_normal_maps_;
    bool has_mipmaps_;
    bool has_dispersion_;
};
