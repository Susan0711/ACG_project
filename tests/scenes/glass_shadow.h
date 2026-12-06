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
    auto check_rgb = [&](const char* label, Vec3 expected) {
        RenderScene scene(world);
        Film film(1,1);
        render_frame(scene, film, RenderSettings{1,1,1,42,SamplingMode::mis});
        const Vec3 rgb = film.pixels.front();
        auto check_channel = [&](char channel, double actual, double target) {
            if (!(std::abs(actual - target) <= tolerance))
                throw std::runtime_error(std::string(label) + " " + channel + ": expected "
                                         + std::to_string(target) + ", got " + std::to_string(actual));
        };
        check_channel('R', rgb.x, expected.x);
        check_channel('G', rgb.y, expected.y);
        check_channel('B', rgb.z, expected.z);
    };
    auto check_frame = [&](const char* label, double expected) {
        check_rgb(label, {expected, expected, expected});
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
    check_rgb("Green-matched shadow", {0, baseline, 0});
    blocker.opacity = 0.5; // Two crossings, each with half coverage in the unmatched bands.
    check_rgb("Half-covered dispersive sphere", {baseline * 0.25, baseline, baseline * 0.25});
    blocker.opacity = 1;
    auto match_band = [&](Wavelength band) {
        blocker.ior = 0; // Evaluate the dispersion offset alone, then solve for n(band) = 1.
        blocker.ior = 1 - blocker.ior_at(band);
    };
    match_band(Wavelength::red);
    check_rgb("Red-matched shadow", {baseline, 0, 0});
    match_band(Wavelength::blue);
    check_rgb("Blue-matched shadow", {0, 0, baseline});
    blocker.ior = 1.0 + 1e-9;
    check_frame("Close but unmatched glass", 0);
    blocker.ior = 1;
    world.scene.objects.push_back(Sphere{{0,0,1},0.12,1});
    check_rgb("Green-matched camera and shadow at depth one", {0, baseline, 0});
    blocker.cauchy_b = 0;
    // A second null sphere on the camera ray must not consume the only bounce.
    check_frame("Index-matched camera and shadow interfaces", baseline);

    world.materials.emplace_back();
    world.scene.objects.push_back(Triangle{{0.25,-1,0.5},{0.75,-1,0.5},{0.5,1,0.5},2});
    check_frame("Opaque blocker inside index-matched sphere", 0);
    world.materials.back().opacity = 0.5;
    check_frame("Half-coverage blocker inside index-matched sphere", baseline * 0.5);

    world.scene.objects.resize(1);
    auto& pane = world.materials.back();
    pane.kind = Kind::thin_glass;
    pane.ior = 1.5;
    pane.opacity = 1;
    pane.color = {1,1,1};
    auto window = [](Vec3 center, double normal_angle) {
        const Vec3 side{0.2*std::cos(normal_angle),0,-0.2*std::sin(normal_angle)};
        const Vec3 up{0,0.2,0};
        return Triangle{center-side-up, center+side-up, center+up, 2};
    };
    constexpr double normal_t = 12.0/13.0;
    constexpr double oblique_t = 0.83623246; // 60 degrees, relative IOR 1.5.
    world.scene.objects.push_back(window({0.5,0,0.5},pi/4));
    check_frame("Normal-incidence thin window", baseline * normal_t);
    world.scene.objects.back() = window({0.5,0,0.5},pi/4+pi/3);
    check_frame("Oblique thin window", baseline * oblique_t);
    world.scene.objects.back() = window({0.5,0,0.5},pi/4+pi/3+pi);
    check_frame("Reversed thin window", baseline * oblique_t);
    pane.opacity = 0.5;
    check_frame("Half-covered thin window", baseline * (1+oblique_t)/2);
    pane.opacity = 1;
    world.scene.objects.push_back(window({0.7,0,0.7},pi/4));
    check_frame("Two separate windows", baseline * normal_t * oblique_t);

    // Red is visible only straight ahead, green only on escape. Both branches
    // must share the same Fresnel probabilities used by a shadow segment.
    world.scene.objects = {window({0,0,1},pi/3), window({0,0,0},0)};
    std::get<Triangle>(world.scene.objects.back()).material_id = 0;
    world.materials[0].kind = Kind::emissive;
    world.materials[0].color = {1,0,0};
    world.lights.points.clear();
    world.lights.background = {0,1,0};
    Film camera(1,1);
    render_frame(RenderScene(world), camera, RenderSettings{32768,1,1,42,SamplingMode::mis});
    const Vec3 rgb = camera.pixels.front();
    if (!(std::abs(rgb.x-oblique_t) < 0.012 && std::abs(rgb.y-(1-oblique_t)) < 0.012
          && std::abs(rgb.x+rgb.y-1) <= tolerance && rgb.z == 0))
        throw std::runtime_error("Thin window camera reflection/transmission split");
}
