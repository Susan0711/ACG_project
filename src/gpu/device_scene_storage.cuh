#pragma once
#include "gpu/device_scene.cuh"
#include "gpu/renderer.h"
#include "common/cuda_check.cuh"
#include "scene/camera.h"

namespace wf {
CameraData pack_camera(const Camera&, Vec3 coordinate_origin);

template<class T> class Buffer {
public:
    T* ptr=nullptr;
    Buffer()=default;
    explicit Buffer(size_t n) { allocate(n); }
    Buffer(const Buffer&)=delete;
    Buffer& operator=(const Buffer&)=delete;
    ~Buffer() { if (ptr) cudaFree(ptr); }
    void allocate(size_t n) { if (n) check(cudaMalloc(&ptr,n*sizeof(T)),"allocate CUDA buffer"); }
    void upload(const std::vector<T>& v) {
        allocate(v.size());
        if (!v.empty()) check(cudaMemcpy(ptr,v.data(),v.size()*sizeof(T),cudaMemcpyHostToDevice),"upload shading data");
    }
};
}
struct CudaWavefront::Storage {
    explicit Storage(const CudaBVH& tree) : bvh(tree) {}
    const CudaBVH& bvh;
    Camera initial_camera;
    wf::SceneView view{};
    wf::Buffer<wf::Object> objects;
    wf::Buffer<wf::MaterialData> materials;
    wf::Buffer<wf::V> normals,pixels;
    wf::Buffer<wf::Map> maps;
    wf::Buffer<wf::Level> levels;
    wf::Buffer<wf::Point> points;
    wf::Buffer<wf::Area> areas;
    wf::Buffer<wf::EnvironmentCell> environment;
    wf::Buffer<DensityPuff<wf::V,float>> puffs;
};
