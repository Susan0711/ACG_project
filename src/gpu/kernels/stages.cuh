#pragma once
#include "gpu/path_state.cuh"

namespace wf {
__global__ void initialize_free(int* free_ids);
__global__ void refill(SceneView scene,Frame frame,uint64_t base,int sample,int live,int add,
                       const int* free_ids,int* ids,Path* paths);
__global__ void gather(const int* ids,const Path* paths,fp32::Ray* rays,int n);
__global__ void classify(SceneView s,Frame f,const int* ids,Path* paths,const fp32::Hit* hits,
                         Vertex* vertices,int n,Counts* counts);
__global__ void light_samples(SceneView s,Frame f,const int* ids,Path* paths,const Vertex* vertices,
                              int first,int lights,int n,fp32::Ray* rays,ShadowTerm* terms);
__global__ void resolve_shadows(Vertex* vertices,const ShadowTerm* terms,const float* transmission,
                                int lights,int n,Counts* counts);
__global__ void finish_paths(SceneView s,Frame f,uint64_t base,Path* paths,const Vertex* vertices,
                             const int* ids,int n,int* next,int* free_ids,Counts* counts,V* samples);
__global__ void accumulate(Frame f,uint64_t base,int size,const V* samples,V* film);
__global__ void normalize(V* film,int n,int spp);
} // namespace wf
