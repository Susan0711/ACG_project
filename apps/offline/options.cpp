#include "options.h"
#include "accel/traversal.h"
#include "scene/world.h"
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <string>
#include <string_view>

namespace {
bool read_option(std::string_view text, int maximum, std::optional<int>& option, int minimum = 1) {
    if (option) return false;
    int value = 0;
    const char* end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end || value < minimum || value > maximum) return false;
    option = value;
    return true;
}

} // namespace

bool parse_arguments(int argc, char** argv, Options& options) {
    for (int i = 1; i < argc; ++i) {
        const std::string_view arg = argv[i];
        const auto equals = arg.find('=');
        const auto option = arg.substr(0, equals);
        if (equals == std::string_view::npos && i + 1 == argc) return false;
        const auto value = equals == std::string_view::npos ? std::string_view(argv[++i]) : arg.substr(equals+1);
        if (value.empty()) return false;
        if (option == "--scene" && options.scene_path.empty()) {
            options.scene_path = std::filesystem::u8path(value);
        } else if (option == "--width") {
            if (!read_option(value, FilmSize::max_dimension, options.width)) return false;
        } else if (option == "--height") {
            if (!read_option(value, FilmSize::max_dimension, options.height)) return false;
        } else if (option == "--spp") {
            if (!read_option(value, std::numeric_limits<int>::max(), options.spp)) return false;
        } else if (option == "--seed") {
            if (!read_option(value, std::numeric_limits<int>::max(), options.seed, 0)) return false;
        } else if (option == "--depth") {
            if (!read_option(value, 128, options.depth)) return false;
        } else if (option == "--linear" && options.linear_path.empty()) {
            options.linear_path = std::filesystem::u8path(value);
            if (options.linear_path.extension() != ".pfm") return false;
        } else if (option == "--exposure" && !options.exposure) {
            const std::string number(value);
            char* end = nullptr;
            const double exposure = std::strtod(number.c_str(), &end);
            if (end != number.c_str()+number.size() || !std::isfinite(exposure) || !(exposure > 0)) return false;
            options.exposure = exposure;
        } else if (option == "--threads") {
            if (!read_option(value, RenderSettings::max_threads, options.threads)) return false;
        } else if (option == "--backend" && !options.gpu.has_value()) {
            if (value == "gpu") options.gpu = true;
            else if (value == "cpu") options.gpu = false;
            else return false;
        } else if (option == "--gpu-refill-threshold") {
            if (!read_option(value, CudaBVH::capacity, options.refill_threshold, 0)) return false;
        } else if (option == "--bvh" && !options.bvh) {
            if (value == "median") options.bvh = BVHSplit::median;
            else if (value == "sah") options.bvh = BVHSplit::sah;
            else return false;
        } else if (option == "--mode" && !options.mode) {
            if (value == "bsdf") options.mode = SamplingMode::bsdf;
            else if (value == "nee") options.mode = SamplingMode::nee;
            else if (value == "mis") options.mode = SamplingMode::mis;
            else return false;
        } else {
            return false;
        }
    }
    return !options.scene_path.empty() && (!options.refill_threshold || options.gpu.value_or(false));
}
