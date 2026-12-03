#pragma once
#include "core/vec3.h"

template<class T>
ACG_HD inline T dielectric_fresnel(T cosine, T incident_ior, T transmitted_ior) {
    const T c = cosine < 0 ? 0 : (cosine > 1 ? 1 : cosine);
    if (incident_ior == transmitted_ior) return 0;
    const T eta = incident_ior / transmitted_ior;
    const T sin2 = eta * eta * (1 - c*c);
    if (sin2 >= 1) return 1;
    const T ct = std::sqrt(1 - sin2);
    const T rs = (incident_ior*c - transmitted_ior*ct) / (incident_ior*c + transmitted_ior*ct);
    const T rp = (transmitted_ior*c - incident_ior*ct) / (transmitted_ior*c + incident_ior*ct);
    return (rs*rs + rp*rp) * T(0.5);
}

// Sum internal reflections between the two faces of a lossless parallel pane.
template<class T>
ACG_HD inline T thin_glass_reflectance(T abs_cosine, T relative_ior) {
    const T f = dielectric_fresnel(abs_cosine, T(1), relative_ior);
    return 2*f / (1+f);
}
