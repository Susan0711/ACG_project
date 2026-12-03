#pragma once
#include "render_scene.h"
#include <stdexcept>
#include <string>

// The one-pixel camera looks straight at the origin. Only the shadow segment
// from the plate to the point light crosses the blocker at (0.5, 0, 0.5).
template<class RenderFrame>
void check_glass_shadow(RenderFrame render_frame, double tolerance) {
    World world;
    world.camera = {{0,0,2}, {0,0,0}, 1e-7};
    world.materials.resize(2);
    world.materials[0].color = {0.5,0.5,0.5};
    world.scene.objects.push_back(Triangle{{-5,-5,0},{5,-5,0},{0,5,0},0});
    world.lights.points.push_back({{1,0,1},{pi,pi,pi}});
    const double baseline = 0.5 / (2 * std::sqrt(2.0));
    auto check_frame = [&](const char* label, double expected) {
        RenderScene scene(world);
        Film film(1,1);
        render_frame(scene, film, RenderSettings{1,1,1,42,SamplingMode::mis});
        const Vec3 rgb = film.pixels.front();
        for (double channel : {rgb.x,rgb.y,rgb.z})
            if (!(std::abs(channel - expected) <= tolerance))
                throw std::runtime_error(std::string(label) + ": expected " + std::to_string(expected)
                                         + ", got " + std::to_string(channel));
    };
    check_frame("Empty shadow segment", baseline);
    auto& blocker = world.materials[1];
    blocker.kind = Kind::glass;
    blocker.ior = 1;
    world.scene.objects.push_back(Sphere{{0.5,0,0.5},0.12,1});
    check_frame("Index-matched glass", baseline);
    blocker.ior = 1.5;
    check_frame("Refractive glass", 0);
    blocker.ior = 1;
    blocker.cauchy_b = 0.005;
    check_frame("Dispersive glass", 0);
    blocker.cauchy_b = 0;
    // A second null sphere on the camera ray must not consume the only bounce.
    world.scene.objects.push_back(Sphere{{0,0,1},0.12,1});
    check_frame("Index-matched camera and shadow interfaces", baseline);

    world.materials.emplace_back();
    world.scene.objects.push_back(Triangle{{0.25,-1,0.5},{0.75,-1,0.5},{0.5,1,0.5},2});
    check_frame("Opaque blocker inside index-matched sphere", 0);
    world.materials.back().opacity = 0.5;
    check_frame("Half-coverage blocker inside index-matched sphere", baseline * 0.5);
}
