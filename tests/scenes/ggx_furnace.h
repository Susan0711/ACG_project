#pragma once
#include "render_scene.h"
#include <iostream>
#include <stdexcept>

template<class RenderFrame>
void check_ggx_furnace(RenderFrame render_frame) {
    World world;
    auto environment = std::make_shared<Environment>();
    environment->width = 4;
    environment->height = 2;
    environment->pixels.assign(8,{1,1,1});
    environment->prepare();
    world.lights.hdr = environment;
    world.materials = {{Kind::principled,{1,1,1}}};
    world.materials[0].metallic = 1;
    world.scene.objects.emplace_back(Triangle{{-10,-10,0},{10,-10,0},{0,10,0},0});
    for (double roughness : {0.05,0.25,0.5,0.75,1.0}) {
        world.materials[0].roughness = roughness;
        for (double cosine : {1.0,0.6,0.25}) {
            world.camera = {{std::sqrt(1-cosine*cosine),0,cosine},{0,0,0},1e-7};
            RenderScene scene(world);
            Film film(1,1);
            render_frame(scene,film,RenderSettings{131072,1,1,42,SamplingMode::mis});
            const Vec3 rgb = film.pixels.front();
            for (double c : {rgb.x,rgb.y,rgb.z})
                if (!(std::abs(c-1) < 0.02)) throw std::runtime_error("White metal furnace energy");
            std::cout << "furnace roughness=" << roughness << " cosine=" << cosine
                      << " RGB=" << rgb.x << ',' << rgb.y << ',' << rgb.z << '\n';
        }
    }
}
