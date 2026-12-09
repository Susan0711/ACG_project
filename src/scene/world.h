#pragma once
#include "accel/bvh_sah.h"
#include "scene/scene_desc.h"
#include <optional>
#include "scene/camera.h"
#include "scene/medium.h"
#include "core/geometry.h"
#include "scene/lights.h"
#include "scene/material.h"

struct FilmSize {
    static constexpr int max_dimension = 16384;
    int width = 256, height = 256;
};

// Mutable description populated by a scene factory, before building an index.
struct World {
    Scene scene;
    std::vector<Material> materials;
    Lighting lights;
    Camera camera;
    FilmSize film_size;
    Medium medium;
    void add_area(AreaLight light);
};

struct ShadowSegment { Ray ray; double distance; };

enum class Acceleration { linear, bvh };

// Own the geometry and its index together for the lifetime of a render.
class RenderScene {
public:
    explicit RenderScene(World world, Acceleration backend = Acceleration::bvh, BVHSplit split = BVHSplit::median);
    SceneDesc description() const & {
        return {&world_.scene, world_.materials.data(), world_.materials.size(),
                &world_.lights, &world_.camera, &world_.medium,
                bvh_ ? &*bvh_ : nullptr, has_mipmaps_, has_dispersion_};
    }
    SceneDesc description() const && = delete;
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
