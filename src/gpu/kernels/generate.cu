#include "gpu/kernels/stages.cuh"
#include "gpu/kernels/camera_path.cuh"
#include "accel/traversal.h"

namespace wf {
__global__ void initialize_free(int* free_ids) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<CudaBVH::capacity) free_ids[i]=i;
}
__global__ void refill(SceneView scene,Frame frame,uint64_t base,int sample,int live,int add,
                       const int* free_ids,int* ids,Path* paths) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=add) return;
    const int slot=free_ids[CudaBVH::capacity-live-i-1];
    ids[live+i]=slot;
    paths[slot]=camera_path(scene,frame,base,sample+i,0);
}
} // namespace wf
