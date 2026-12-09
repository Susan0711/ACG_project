#pragma once
#include "gpu/device_scene.cuh"
#include "common/render_settings.h"

namespace wf {

enum class EventKind { ended, transparent, surface, medium };
struct Frame { int width,height,spp,depth; uint64_t seed; SamplingMode mode; float spread; };
struct Path {
    fp32::Ray ray;
    V result{}, throughput{1,1,1}, previous_position{};
    Random rng;
    float cone=0, advanced=0, previous_pdf=0;
    int sample,band=0,bounce=0,crossings=0;
    bool previous_delta=true;
};
struct Vertex {
    Surface hit;
    BSDFMaterial material;
    EventKind kind;
    V direct;
};
struct ShadowTerm { V weighted; };
struct Counts { int live,dead,error; };
struct SampleAddress { int x,y,sample; };
} // namespace wf
