#pragma once
#include "accel/traversal.h"
#include "cpu/render.h"

struct QueueStats {
    std::uint64_t refills = 0;
    int peak_paths = 0;
};
QueueStats render_wavefront(const RenderScene&, Film&, const RenderSettings&, CudaBVH&, int refill_threshold);
