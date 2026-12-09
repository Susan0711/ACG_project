#pragma once
#include "gpu/renderer.h"
#include "common/cuda_check.cuh"

namespace wf {
struct Timer {
    cudaEvent_t begin{},end{};
    bool enabled;
    DeviceRenderStats& stats;
    Timer(bool p,DeviceRenderStats& s):enabled(p),stats(s) {
        if(enabled) { check(cudaEventCreate(&begin),"create start event"); check(cudaEventCreate(&end),"create end event"); }
    }
    ~Timer() { if(begin) cudaEventDestroy(begin); if(end) cudaEventDestroy(end); }
    void start() { if(enabled) check(cudaEventRecord(begin),"record stage start"); }
    void stop(int stage) {
        check(cudaGetLastError(),"launch wavefront stage");
        if(enabled) {
            check(cudaEventRecord(end),"record stage end"); check(cudaEventSynchronize(end),"wait for stage");
            float ms; check(cudaEventElapsedTime(&ms,begin,end),"measure stage"); stats.stage_ms[stage]+=ms;
        }
    }
};
struct SamplingEvents {
    cudaEvent_t start{}, stop{};
    SamplingEvents() {
        check(cudaEventCreate(&start),"create sampling start event");
        const auto error=cudaEventCreate(&stop);
        if(error!=cudaSuccess) { cudaEventDestroy(start); check(error,"create sampling end event"); }
    }
    ~SamplingEvents() { cudaEventDestroy(start); cudaEventDestroy(stop); }
};
} // namespace wf
