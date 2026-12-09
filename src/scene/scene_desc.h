#pragma once
#include <cstddef>
#include <type_traits>

struct BVH;
struct Scene;
struct Material;
class Lighting;
struct Camera;
struct Medium;

// Borrowed host data used for FP64 rendering and FP32 device upload.
// The owning RenderScene must outlive all reads through this descriptor.
struct SceneDesc {
    const Scene* geometry;
    const Material* materials;
    std::size_t material_count;
    const Lighting* lights;
    const Camera* camera;
    const Medium* medium;
    const BVH* bvh;  // Null for a scene prepared for linear traversal.
    bool uses_mipmaps;
    bool uses_dispersion;
};
static_assert(std::is_trivial_v<SceneDesc> && std::is_standard_layout_v<SceneDesc>);
