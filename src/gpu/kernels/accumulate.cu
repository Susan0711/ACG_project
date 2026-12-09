#include "gpu/kernels/stages.cuh"

namespace wf {
__global__ void accumulate(Frame f,uint64_t base,int size,const V* samples,V* film) {
    const int pixel=blockIdx.x*blockDim.x+threadIdx.x;
    if(pixel>=f.width*f.height) return;
    const int x=pixel%f.width,y=pixel/f.width,x0=(x/16)*16,y0=(y/16)*16;
    const int w=min(16,f.width-x0),h=min(16,f.height-y0),area=w*h;
    const uint64_t first=(uint64_t(y0)*f.width+uint64_t(x0)*h)*f.spp+(y-y0)*w+x-x0;
    const uint64_t end=base+size;
    if(first>=end || first+uint64_t(f.spp-1)*area<base) return;
    uint64_t k=first;
    if(k<base) k+=((base-k+area-1)/area)*area;
    const uint64_t last=first+uint64_t(f.spp)*area;
    V color=film[pixel];
    for(;k<end && k<last;k+=area) color=color+samples[k-base];
    film[pixel]=color;
}
__global__ void normalize(V* film,int n,int spp) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<n) film[i]=film[i]*(1.f/spp);
}
} // namespace wf
