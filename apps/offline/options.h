#pragma once
#include "accel/bvh_sah.h"
#include "common/render_settings.h"
#include <filesystem>
#include <optional>

struct Options {
    std::filesystem::path scene_path, linear_path;
    std::optional<int> width, height, spp, threads, depth, seed;
    std::optional<double> exposure;
    std::optional<bool> gpu;
    std::optional<int> refill_threshold;
    std::optional<BVHSplit> bvh;
    std::optional<SamplingMode> mode;
};

bool parse_arguments(int argc, char** argv, Options& options);
