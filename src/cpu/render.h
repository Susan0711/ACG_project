#pragma once
#include "film/film.h"
#include "common/render_settings.h"
#include "scene/world.h"

Sampler pixel_sampler(std::uint64_t seed, std::size_t pixel, int sample);
Ray camera_sample(const RenderScene&, const Film&, int x, int y, double spread, Sampler&);

// Render one frame into the supplied film using a shared, prepared scene.
void render(const RenderScene& scene, Film& film, const RenderSettings& settings);
