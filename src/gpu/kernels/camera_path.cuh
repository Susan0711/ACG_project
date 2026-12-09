#pragma once
#include "gpu/path_state.cuh"

namespace wf {
__device__ inline SampleAddress address(const Frame& f,uint64_t ordinal) {
    const uint64_t row_stride=uint64_t(f.width)*16*f.spp;
    const int y0=int(ordinal/row_stride)*16;
    ordinal%=row_stride;
    const int h=min(16,f.height-y0);
    const uint64_t tile_stride=uint64_t(h)*16*f.spp;
    const int x0=int(ordinal/tile_stride)*16;
    ordinal%=tile_stride;
    const int w=min(16,f.width-x0),pixel=int(ordinal%(w*h));
    return {x0+pixel%w,y0+pixel/w,int(ordinal/(w*h))};
}
__device__ inline Path camera_path(const SceneView& s,Frame f,uint64_t base,int sample,int band) {
    Path p{};
    p.sample=sample; p.band=band;
    const auto a=address(f,base+sample);
    const uint64_t pixel=uint64_t(a.y)*f.width+a.x;
    p.rng.state=sample_mix(f.seed ^ sample_mix(pixel+0x9e3779b97f4a7c15ULL) ^ sample_mix(uint64_t(a.sample)+0xd1b54a32d192ed03ULL));
    const auto c=s.camera;
    const float u=(a.x+p.rng.next())/f.width,v=(a.y+p.rng.next())/f.height;
    V o=c.origin;
    V d=(c.forward+c.right*((2*u-1)*(float(f.width)/f.height)*c.scale)+c.up*((1-2*v)*c.scale)).normalized();
    if(c.lens>0) {
        const V focal=d*(c.focus/d.dot(c.forward));
        const float r=c.lens*sqrtf(p.rng.next()),angle=2*pi*p.rng.next();
        const V offset=c.right*(r*cosf(angle))+c.up*(r*sinf(angle));
        o=o+offset; d=(focal-offset).normalized();
    }
    float time=c.open;
    if(c.close>c.open) time+=(c.close-c.open)*p.rng.next();
    p.ray={o,d,time,0,CUDART_INF_F};
    return p;
}
} // namespace wf
