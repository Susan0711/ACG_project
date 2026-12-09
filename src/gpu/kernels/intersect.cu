#include "gpu/kernels/stages.cuh"

namespace wf {
__global__ void gather(const int* ids,const Path* paths,fp32::Ray* rays,int n) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<n) rays[i]=paths[ids[i]].ray;
}
} // namespace wf
