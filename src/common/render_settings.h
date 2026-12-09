#pragma once
#include <cstdint>

enum class SamplingMode { bsdf, nee, mis };

struct RenderSettings {
    static constexpr int max_threads = 256;
    int spp=64, depth=16, threads=1;
    std::uint64_t seed=1;
    SamplingMode mode=SamplingMode::nee;
};
