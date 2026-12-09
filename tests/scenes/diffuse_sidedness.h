#pragma once
#include "cpu/render.h"
#include "cpu/materials/material.h"
#include <stdexcept>

template<class RenderFrame>
void check_diffuse_sidedness(RenderFrame render_frame, double tolerance) {
    World world;
    world.materials = {{Kind::diffuse,{0.5,0.5,0.5}}};
    world.scene.objects.emplace_back(Triangle{{-4,-4,0},{4,-4,0},{0,4,0},0});
    auto& card = std::get<Triangle>(world.scene.objects.front());
    const Vec3 tilted = Vec3{3,0,1}.normalized();
    const RenderSettings settings{1,1,1,42,SamplingMode::mis};
    auto check_rgb = [tolerance](Vec3 value, double expected, const char* message) {
        for (double c : {value.x, value.y, value.z})
            if (!(std::abs(c - expected) <= tolerance)) throw std::runtime_error(message);
    };

    for (double side : {1., -1.}) {
        world.camera = {{0,0,2*side},{0,0,0},1e-7};
        world.lights.background = {};
        for (Vec3 normal : {Vec3{0,0,1}, tilted}) {
            card.corner_normals = std::array<Vec3,3>{normal,normal,normal};
            for (double lamp_side : {-1., 1.}) {
                const Vec3 position{side,0,side*lamp_side};
                world.lights.points = {{position,{pi,pi,pi}}};
                Film film(1,1);
                render_frame(RenderScene(world),film,settings);
                // Albedo / pi * intensity / distance^2 * shading cosine.
                const double expected = lamp_side < 0 ? 0 : 0.25 * (normal*side).dot(position.normalized());
                check_rgb(film.pixels.front(),expected,"Diffuse card received incorrect direct light");
            }
        }

        // In a white background a single cosine sample returns the albedo or zero.
        // Replay its unclipped direction by aligning the reference geometric and shading normals.
        world.lights.points.clear();
        world.lights.background = {1,1,1};
        RenderScene scene(world);
        Film film(32,16);
        render_frame(scene,film,settings);
        int rejected = 0;
        for (int y=0; y<film.height; ++y) for (int x=0; x<film.width; ++x) {
            const int i = y*film.width+x;
            auto rng = pixel_sampler(settings.seed,i,0);
            const auto ray = camera_sample(scene,film,x,y,0,rng);
            HitRecord hit;
            if (!scene.intersect(ray,0,10,hit)) throw std::runtime_error("Diffuse test ray missed the card");
            auto aligned = hit;
            aligned.outward_normal = hit.normal * side;
            auto reference_rng = rng;
            const auto reference = sample_bsdf(world.materials[0],ray,aligned,reference_rng);
            const bool allowed = reference.direction.z * side > 0;
            const auto sample = sample_bsdf(world.materials[0],ray,hit,rng);
            const Vec3 error = sample.direction - reference.direction;
            if (rng.state != reference_rng.state || error.dot(error) > 1e-20 ||
                sample.pdf != (allowed ? reference.pdf : 0))
                throw std::runtime_error("Diffuse sample changed its draw or used the wrong PDF");
            const double expected = allowed ? 0.5 : 0;
            check_rgb(sample.weight,expected,"Incorrect diffuse bounce weight");
            check_rgb(film.pixels[i],expected,"Incorrect single-bounce diffuse radiance");
            if (!allowed) ++rejected;
        }
        if (rejected == 0 || rejected == film.width*film.height)
            throw std::runtime_error("Diffuse bounce test must exercise both hemispheres");
    }
}
