#pragma once
#include "film/film.h"
#include "accel/traversal.h"
#include "common/render_settings.h"

#include <array>

struct Camera;
class RenderScene;
struct SceneDesc;

namespace wf { struct SceneView; }

struct DeviceRenderStats {
    uint64_t rounds=0, refills=0, main_queries=0, shadow_slots=0, control_bytes=0, film_bytes=0;
    int peak_paths=0;
    // Milliseconds inside CUDA stages. Timing enabled only for a profiling run.
    std::array<double,6> stage_ms{};
    double sampling_span_ms=0, readback_seconds=0;
};
class CudaWavefront {
public:
    static std::unique_ptr<CudaWavefront> upload(const SceneDesc&);
    static std::unique_ptr<CudaWavefront> upload(const RenderScene&);
    // The parity tools supply their own tree, which must outlive this renderer.
    CudaWavefront(const SceneDesc&, const CudaBVH&);
    CudaWavefront(const RenderScene&,const CudaBVH&);
    ~CudaWavefront();
    wf::SceneView device_scene() const;
    // Sampling budget is settings.spp per pixel. Each call produces one complete image.
    DeviceRenderStats render_frame(const Camera&, Film&, const RenderSettings&, int threshold, bool profile=false);
    DeviceRenderStats render_frame(Film&,const RenderSettings&,int threshold,bool profile=false);
    DeviceRenderStats render(Film& film,const RenderSettings& settings,int threshold,bool profile=false) {
        return render_frame(film,settings,threshold,profile);
    }
private:
    struct Storage;
    std::unique_ptr<CudaBVH> owned_bvh_;
    std::unique_ptr<Storage> storage_;
};
