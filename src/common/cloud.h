#pragma once

#include <cmath>

#if defined(__CUDACC__)
#define ACG_CLOUD_HD __host__ __device__
#else
#define ACG_CLOUD_HD
#endif

template<class Vector, class Scalar>
struct DensityPuff {
    Vector center, inverse_radius;
    Scalar peak;
    Vector glow{};
};

// Compact, C1-continuous density: peak * (1 - r²)² within an ellipsoid.
template<class Vector, class Scalar>
ACG_CLOUD_HD inline Scalar puff_density(const DensityPuff<Vector, Scalar>& puff, Vector point) {
    const auto delta = point - puff.center;
    const Vector p{delta.x * puff.inverse_radius.x, delta.y * puff.inverse_radius.y,
                   delta.z * puff.inverse_radius.z};
    const Scalar q = Scalar(1) - p.dot(p);
    return q > 0 ? puff.peak * q * q : Scalar(0);
}

template<class Scalar>
ACG_CLOUD_HD inline Scalar puff_integral(Scalar u) {
    const Scalar u2 = u * u;
    return u * (Scalar(1) + u2 * (Scalar(-2) / Scalar(3) + u2 / Scalar(5)));
}

template<class Vector, class Scalar>
ACG_CLOUD_HD inline Scalar cavity_length(Vector center, Scalar radius, Vector origin, Vector direction,
                                        Scalar begin, Scalar speed, Scalar length) {
    if (!(radius > 0 && speed > 0 && length > 0)) return 0;
    const Vector local = origin - center;
    const Scalar a = direction.dot(direction);
    const Scalar middle = -local.dot(direction) / a;
    const Vector closest = local + direction * middle;
    const Scalar q = radius * radius - closest.dot(closest);
    if (!(q > 0)) return 0;
    const Scalar delta = std::sqrt(q / a);
    const Scalar end = begin + length / speed;
    const Scalar lo = begin > middle - delta ? begin : middle - delta;
    const Scalar hi = end < middle + delta ? end : middle + delta;
    return hi > lo ? (hi - lo) * speed : Scalar(0);
}

template<class Vector, class Scalar>
ACG_CLOUD_HD inline Scalar puff_depth(const DensityPuff<Vector, Scalar>& puff, Vector origin, Vector direction,
                                     Scalar begin, Scalar end, Scalar speed) {
    const auto delta = origin - puff.center;
    const auto inv = puff.inverse_radius;
    const Vector o{delta.x * inv.x, delta.y * inv.y, delta.z * inv.z};
    const Vector d{direction.x * inv.x, direction.y * inv.y, direction.z * inv.z};
    const Scalar a = d.dot(d);
    if (!(a > 0)) return 0;
    const Scalar middle = -o.dot(d) / a;
    const auto closest = o + d * middle;
    const Scalar q = Scalar(1) - closest.dot(closest);
    if (!(q > 0)) return 0;
    const Scalar radius = std::sqrt(q / a);
    const Scalar lo = (begin - middle) / radius, hi = (end - middle) / radius;
    const Scalar u = lo > -1 ? lo : -1, v = hi < 1 ? hi : 1;
    return v > u ? puff.peak * q * q * speed * radius * (puff_integral(v) - puff_integral(u)) : Scalar(0);
}

#undef ACG_CLOUD_HD
