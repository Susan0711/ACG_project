#pragma once
#include "common/host_device.h"
#include <cstdint>

ACG_HD inline std::uint64_t sample_mix(std::uint64_t x) {
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;
    return x^(x>>31);
}

ACG_HD inline std::uint64_t next_sample_bits(std::uint64_t& state) {
    state += 0x9e3779b97f4a7c15ULL;
    return sample_mix(state) >> 11;
}

struct Sampler {
    std::uint64_t state;
    ACG_HD double next() { return double(next_sample_bits(state)) * 0x1.0p-53; }
};
