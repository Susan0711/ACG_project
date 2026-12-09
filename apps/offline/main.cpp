#include "cpu/render.h"
#include "scene/scene_loader.h"
#include "options.h"
#ifdef ACG_CUDA
#include "gpu/renderer.h"
#endif
#include <cstdlib>
#include <chrono>
#include <exception>
#include <iomanip>
#include <iostream>
#include <utility>

int main(int argc, char** argv) {
    Options options;
    auto& path = options.scene_path;
    try {
        RenderSettings settings;
        if (!parse_arguments(argc, argv, options)) {
            std::cerr << "Usage: path_tracer --scene <file.json> [--linear <file.pfm>] [--seed <integer>] [--depth <1-128>] [--exposure <gain>] [--width <1-" << FilmSize::max_dimension
                      << ">] [--height <1-" << FilmSize::max_dimension << ">] [--spp <positive integer>] [--threads <1-"
                      << RenderSettings::max_threads << ">] [--backend cpu|gpu] [--gpu-refill-threshold 0-32768] [--bvh sah|median] [--mode bsdf|nee|mis]\n";
            return 1;
        }
        if (!path.has_parent_path()) path = std::filesystem::path("scene") / path;
        settings.spp = options.spp.value_or(settings.spp);
        settings.depth = options.depth.value_or(settings.depth);
        if (options.seed) settings.seed = *options.seed;
        settings.threads = options.threads.value_or(settings.threads);
        settings.mode = options.mode.value_or(settings.mode);

#ifndef ACG_CUDA
        if (options.gpu.value_or(false)) throw std::runtime_error("GPU backend requires a build with -DACG_CUDA=ON");
#endif
        using Clock = std::chrono::steady_clock;
        const auto parse_start = Clock::now();
        World world = load_scene_file(path);
        const auto scene_load_seconds = std::chrono::duration<double>(Clock::now()-parse_start).count();
        std::cout << "Loaded " << path.generic_u8string()
                  << " (primitives=" << world.scene.objects.size()
                  << ", materials=" << world.materials.size() << ")\n";

        const int width = options.width.value_or(world.film_size.width);
        const int height = options.height.value_or(world.film_size.height);
        const auto bvh_start = Clock::now();
        RenderScene scene(std::move(world), Acceleration::bvh, options.bvh.value_or(BVHSplit::sah));
        const auto scene_prepare_seconds = std::chrono::duration<double>(Clock::now()-bvh_start).count();
        Film film(width, height);
        std::cout << "Prepared RenderScene and Film (" << film.width << 'x' << film.height << ")\n";

#ifdef ACG_CUDA
        std::unique_ptr<CudaWavefront> wavefront;
        const bool profile = std::getenv("ACG_CUDA_PROFILE") != nullptr;
        if (options.gpu.value_or(false)) {
            const auto upload = std::chrono::steady_clock::now();
            wavefront = CudaWavefront::upload(scene.description());
            std::cout << "gpu_prepare_seconds=" << std::chrono::duration<double>(std::chrono::steady_clock::now()-upload).count() << '\n';
        }
        DeviceRenderStats queue;
        const int threshold = options.refill_threshold.value_or(CudaBVH::capacity/4);
#endif
        const auto start = std::chrono::steady_clock::now();
#ifdef ACG_CUDA
        if (wavefront) queue = wavefront->render_frame(scene.camera(),film,settings,threshold,profile);
        else
#endif
            render(scene, film, settings);
        const std::chrono::duration<double> elapsed = std::chrono::steady_clock::now() - start;
        std::cout << "Rendered " << film.pixels.size() << " pixels ("
                  << settings.spp << " samples/pixel, threads=" << settings.threads << ")\n";
        std::cout << "render_seconds=" << std::fixed << std::setprecision(6) << elapsed.count() << '\n';
        const char* output_path = "path.ppm";
        const auto encode = Clock::now();
        film.write(output_path, options.exposure.value_or(1));
        const auto tone_encode_seconds = std::chrono::duration<double>(Clock::now()-encode).count();
        std::cout << "Wrote " << output_path << '\n';
        std::cout << "scene_load_seconds=" << scene_load_seconds << '\n'
                  << "scene_prepare_seconds=" << scene_prepare_seconds << '\n'
                  << "tone_encode_seconds=" << tone_encode_seconds << '\n';
        std::cout << "seed=" << settings.seed << " depth=" << settings.depth << '\n';

#ifdef ACG_CUDA
        if (wavefront) {
            std::cout << "gpu_sampling_span_seconds=" << queue.sampling_span_ms / 1000 << '\n'
                      << "gpu_readback_seconds=" << queue.readback_seconds << '\n';
            std::cout << "gpu_refill_threshold=" << threshold << " capacity=" << CudaBVH::capacity
                      << " peak_active=" << queue.peak_paths << " refills=" << queue.refills
                      << " main_queries=" << queue.main_queries << " shadow_slots=" << queue.shadow_slots
                      << " rounds=" << queue.rounds << " control_d2h_bytes=" << queue.control_bytes
                      << " film_d2h_bytes=" << queue.film_bytes << '\n';
            if (profile) {
                const char* names[]={"queue","closest","shade_light","visibility","resolve_advance","film"};
                for (int i=0;i<6;++i) std::cout << "gpu_" << names[i] << "_ms=" << queue.stage_ms[i] << '\n';
            }
        }
#endif
        if (!options.linear_path.empty()) {
            const auto write_start = Clock::now();
            film.write_linear(options.linear_path.u8string());
            std::cout << "linear_write_seconds=" << std::chrono::duration<double>(Clock::now()-write_start).count() << '\n';
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Error processing " << path.generic_u8string() << ": " << error.what() << '\n';
        return 1;
    }
}
