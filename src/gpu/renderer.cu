#include "gpu/device_scene_storage.cuh"
#include "gpu/kernels/stages.cuh"
#include "gpu/profiler.cuh"
#include <algorithm>
#include <chrono>
#include <limits>

namespace wf {
constexpr int capacity=CudaBVH::capacity, window_size=8*capacity, light_group=4;
inline int blocks(int n) { return (n+255)/256; }
} // namespace wf

DeviceRenderStats CudaWavefront::render_frame(Film& film,const RenderSettings& settings,int threshold,bool profile) {
    return render_frame(storage_->initial_camera, film, settings, threshold, profile);
}

DeviceRenderStats CudaWavefront::render_frame(const Camera& camera, Film& film, const RenderSettings& settings,
                                             int threshold, bool profile) {
    using namespace wf;
    if(threshold<0 || threshold>capacity || settings.spp<1 || settings.depth<1 || settings.threads<1 ||
       settings.threads>RenderSettings::max_threads) throw std::invalid_argument("Invalid CUDA render settings");
    camera.validate();
    // Motion bounds in the uploaded BVH cover only its original shutter interval.
    if (camera.shutter_open < storage_->initial_camera.shutter_open ||
        camera.shutter_close > storage_->initial_camera.shutter_close)
        throw std::invalid_argument("Frame shutter exceeds the uploaded BVH interval");
    auto s = storage_->view;
    s.camera = pack_camera(camera, storage_->bvh.coordinate_origin());
    const Frame f{film.width,film.height,settings.spp,settings.depth,settings.seed,settings.mode,
                  s.mipmaps?2*s.camera.scale/film.height:0};
    const int pixel_count=f.width*f.height;
    const uint64_t total=uint64_t(pixel_count)*f.spp;
    Buffer<Path> paths(capacity);
    Buffer<int> ids_a(capacity),ids_b(capacity),free_ids(capacity);
    Buffer<fp32::Ray> queries(capacity*light_group);
    Buffer<fp32::Hit> hits(capacity);
    Buffer<Vertex> vertices(capacity);
    Buffer<ShadowTerm> terms(capacity*light_group);
    Buffer<float> transmission(capacity*light_group);
    Buffer<V> samples(std::min<uint64_t>(window_size,total)),pixels(pixel_count);
    Buffer<Counts> counts(1);
    DeviceRenderStats stats;
    Timer timer(profile,stats);
    SamplingEvents sampling;
    check(cudaEventRecord(sampling.start),"record sampling start");
    check(cudaMemset(pixels.ptr,0,pixel_count*sizeof(V)),"clear film");
    initialize_free<<<blocks(capacity),256>>>(free_ids.ptr);
    int* ids=ids_a.ptr; int* next=ids_b.ptr;
    for(uint64_t base=0;base<total;base+=window_size) {
        const int size=int(std::min<uint64_t>(window_size,total-base));
        int started=0,n=0;
        while(started<size || n) {
            timer.start();
            if((!n || n<threshold) && started<size) {
                const int add=std::min(capacity-n,size-started);
                refill<<<blocks(add),256>>>(s,f,base,started,n,add,free_ids.ptr,ids,paths.ptr);
                n+=add; started+=add; ++stats.refills;
                stats.peak_paths=std::max(stats.peak_paths,n);
            }
            check(cudaMemsetAsync(counts.ptr,0,sizeof(Counts)),"reset path counts");
            gather<<<blocks(n),256>>>(ids,paths.ptr,queries.ptr,n);
            timer.stop(0);
            timer.start();
            storage_->bvh.intersect_device(queries.ptr,hits.ptr,n);
            timer.stop(1);
            timer.start();
            classify<<<blocks(n),256>>>(s,f,ids,paths.ptr,hits.ptr,vertices.ptr,n,counts.ptr);
            timer.stop(2);
            const int lights=f.mode==SamplingMode::bsdf?0:s.light_count();
            for(int first=0;first<lights;first+=light_group) {
                const int m=std::min(light_group,lights-first);
                timer.start();
                light_samples<<<blocks(n),256>>>(s,f,ids,paths.ptr,vertices.ptr,first,m,n,queries.ptr,terms.ptr);
                timer.stop(2);
                timer.start();
                storage_->bvh.shadow_device(queries.ptr,transmission.ptr,m*n);
                timer.stop(3);
                timer.start();
                resolve_shadows<<<blocks(n),256>>>(vertices.ptr,terms.ptr,transmission.ptr,m,n,counts.ptr);
                timer.stop(4); stats.shadow_slots+=uint64_t(m)*n;
            }
            timer.start();
            finish_paths<<<blocks(n),256>>>(s,f,base,paths.ptr,vertices.ptr,ids,n,next,free_ids.ptr,counts.ptr,samples.ptr);
            timer.stop(4);
            Counts host{};
            check(cudaMemcpy(&host,counts.ptr,sizeof(host),cudaMemcpyDeviceToHost),"read queue counts");
            if(host.error || host.live+host.dead!=n) throw std::runtime_error("CUDA path validation failed: "+std::to_string(host.error));
            stats.control_bytes+=sizeof(host); stats.main_queries+=n; ++stats.rounds;
            std::swap(ids,next); n=host.live;
        }
        timer.start();
        accumulate<<<blocks(pixel_count),256>>>(f,base,size,samples.ptr,pixels.ptr);
        timer.stop(5);
    }
    timer.start();
    normalize<<<blocks(pixel_count),256>>>(pixels.ptr,pixel_count,f.spp);
    timer.stop(5);
    check(cudaEventRecord(sampling.stop),"record sampling end");
    check(cudaEventSynchronize(sampling.stop),"wait for sampling end");
    float sampling_ms=0;
    check(cudaEventElapsedTime(&sampling_ms,sampling.start,sampling.stop),"time sampling span");
    stats.sampling_span_ms=sampling_ms;
    std::vector<V> rgb(pixel_count);
    stats.film_bytes=rgb.size()*sizeof(V);
    const auto readback_start=std::chrono::steady_clock::now();
    check(cudaMemcpy(rgb.data(),pixels.ptr,stats.film_bytes,cudaMemcpyDeviceToHost),"download linear film");
    stats.readback_seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-readback_start).count();
    for(int i=0;i<pixel_count;++i) film.pixels[i]={rgb[i].x,rgb[i].y,rgb[i].z};
    return stats;
}
