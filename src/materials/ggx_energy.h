#pragma once
#include "core/vec3.h"

namespace ggx {
inline constexpr int roughness_steps = 32, cosine_steps = 64, row_size = cosine_steps+2;
inline constexpr float energy_table[] = {
#include "materials/ggx_energy_data.inc"
};
static_assert(sizeof(energy_table)/sizeof(float) == (roughness_steps+1)*row_size,
              "GGX energy table dimensions must match the lookup");
#ifdef __CUDACC__
static __device__ __constant__ float device_energy_table[] = {
#include "materials/ggx_energy_data.inc"
};
#endif
ACG_HD inline float energy_entry(int index) {
#ifdef __CUDA_ARCH__
    return device_energy_table[index];
#else
    return energy_table[index];
#endif
}
template<class T> struct Energy { T directional, average; };

template<class T>
ACG_HD inline Energy<T> energy(T roughness, T cosine) {
    const T r = roughness < 0 ? 0 : (roughness > 1 ? 1 : roughness);
    const T c = cosine < 0 ? 0 : (cosine > 1 ? 1 : cosine);
    const T x = r*roughness_steps, y = std::sqrt(c)*cosine_steps;
    const int i = int(x) < roughness_steps ? int(x) : roughness_steps-1;
    const int j = int(y) < cosine_steps ? int(y) : cosine_steps-1;
    const T u = x-i, v = y-j;
    const int a = i*row_size+j, b = a+row_size;
    const T lower = energy_entry(a)*(1-v)+energy_entry(a+1)*v;
    const T upper = energy_entry(b)*(1-v)+energy_entry(b+1)*v;
    return {lower*(1-u)+upper*u,
            energy_entry(i*row_size+cosine_steps+1)*(1-u)
            + energy_entry((i+1)*row_size+cosine_steps+1)*u};
}

// Reciprocal Kulla-Conty lobe for the metallic fraction of a Principled material.
// https://blog.selfshadow.com/publications/s2017-shading-course/imageworks/s2017_pbs_imageworks_slides_v2.pdf
template<class T>
ACG_HD inline T multiscatter(T base, Energy<T> view, Energy<T> light) {
    const T missing = 1-view.average;
    if (missing <= T(1e-7)) return 0;
    const T fresnel_average = (1+20*base)/21;
    const T factor = fresnel_average*fresnel_average*view.average
                   / (1-fresnel_average*missing);
    return factor*(1-view.directional)*(1-light.directional)/(T(pi)*missing);
}

template<class T>
ACG_HD inline T specular_probability(T metallic, T roughness, T view_cosine) {
    if (metallic == 0) return T(0.5);
    return (T(0.5)+T(0.5)*metallic)
         * (1-metallic*(1-energy(roughness,view_cosine).directional));
}
}
