#pragma once
#include <cuda_runtime.h>
#include "common/fresnel.h"

namespace fp32 {
struct V {
    float x, y, z;
    __host__ __device__ V operator+(V b) const { return {x+b.x,y+b.y,z+b.z}; }
    __host__ __device__ V operator-(V b) const { return {x-b.x,y-b.y,z-b.z}; }
    __host__ __device__ V operator*(float s) const { return {x*s,y*s,z*s}; }
    __device__ float dot(V b) const { return x*b.x+y*b.y+z*b.z; }
    __device__ V cross(V b) const { return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x}; }
    __device__ V normalized() const {
        const float length = sqrtf(dot(*this));
        return length > 0 ? *this*(1.f/length) : V{};
    }
};
struct Ray {
    V origin, direction;
    float time, minimum, maximum;
    unsigned shadow_band_bit = 2u;
};
struct Hit { float t = 0, u = 0, v = 0; int object = -1; };
struct Triangle { V a, b, c, velocity; };
struct Sphere { V center, velocity; float radius; };
struct Node { float lo[3], hi[3]; int end, object, shape; };

__device__ inline float axis(V p, int k) { return k == 0 ? p.x : k == 1 ? p.y : p.z; }
__device__ inline V sub(V a, V b) { return {a.x-b.x, a.y-b.y, a.z-b.z}; }
__device__ inline V translate(V p, V v, float t) {
    return {fmaf(v.x,t,p.x), fmaf(v.y,t,p.y), fmaf(v.z,t,p.z)};
}
__device__ inline float dot(V a, V b) { return fmaf(a.x,b.x,fmaf(a.y,b.y,a.z*b.z)); }

struct SlabAxis { float origin, direction, inv_lo, inv_hi; };
struct Projection { int x, y, z; float sx, sy; };
__device__ inline Projection projection(V d) {
    int z = fabsf(d.x) > fabsf(d.y) ? 0 : 1;
    if (fabsf(d.z) > fabsf(axis(d,z))) z = 2;
    const int x = (z+1)%3, y = (x+1)%3;
    return {x,y,z,axis(d,x)/axis(d,z),axis(d,y)/axis(d,z)};
}
__device__ inline bool box_hit(const Node& n, const SlabAxis axes[3], float enter, float exit) {
    #pragma unroll
    for (int i=0; i<3; ++i) {
        const SlabAxis& a = axes[i];
        if (a.direction == 0) {
            if (a.origin < n.lo[i] || a.origin > n.hi[i]) return false;
            continue;
        }
        // Orient the slab along the ray and enclose both distance endpoints.
        const float near_plane = a.direction < 0 ? -n.hi[i] : n.lo[i];
        const float far_plane = a.direction < 0 ? -n.lo[i] : n.hi[i];
        const float origin = a.direction < 0 ? -a.origin : a.origin;
        const float a0 = __fsub_rd(near_plane,origin), a1 = __fsub_ru(far_plane,origin);
        if (isinf(a.inv_hi)) {
            enter = fmaxf(enter,__fdiv_rd(a0,fabsf(a.direction)));
            exit = fminf(exit,__fdiv_ru(a1,fabsf(a.direction)));
        } else {
            enter = fmaxf(enter,__fmul_rd(a0,a0 < 0 ? a.inv_hi : a.inv_lo));
            exit = fminf(exit,__fmul_ru(a1,a1 < 0 ? a.inv_lo : a.inv_hi));
        }
    }
    return enter <= exit;
}

// All triangles apply the same shear to shared vertices. Reversing an edge
// then reverses its rounded edge function, including at a shared boundary.
__device__ inline V shear(V vertex, V origin, const Projection& p) {
    const V v = sub(vertex,origin);
    const float z = axis(v,p.z);
    return {fmaf(-p.sx,z,axis(v,p.x)), fmaf(-p.sy,z,axis(v,p.y)), z};
}
__device__ inline bool triangle_hit(const Triangle& g, const Ray& r, const Projection& p,
                                    float maximum, Hit& h) {
    const V a = shear(translate(g.a,g.velocity,r.time),r.origin,p);
    const V b = shear(translate(g.b,g.velocity,r.time),r.origin,p);
    const V c = shear(translate(g.c,g.velocity,r.time),r.origin,p);
    const float wa = b.x*c.y-b.y*c.x, wb = c.x*a.y-c.y*a.x, wc = a.x*b.y-a.y*b.x;
    if ((wa < 0 || wb < 0 || wc < 0) && (wa > 0 || wb > 0 || wc > 0)) return false;
    const float sum = wa+wb+wc;
    if (sum == 0 || !isfinite(sum)) return false;
    const float u = wb/sum, v = wc/sum;
    const float z = fmaf(u,b.z-a.z,fmaf(v,c.z-a.z,a.z));
    const float t = z/axis(r.direction,p.z);
    if (!isfinite(t) || t < r.minimum || t > maximum) return false;
    h.t=t; h.u=u; h.v=v;
    return true;
}

__device__ inline bool sphere_hit(const Sphere& s, const Ray& r, float maximum, Hit& h) {
    const V oc = sub(r.origin,translate(s.center,s.velocity,r.time));
    const float a = dot(r.direction,r.direction);
    if (!(a > 0) || !(s.radius > 0)) return false;
    const float center_t = -dot(oc,r.direction)/a;
    const V closest = translate(oc,r.direction,center_t);
    const float radial = fmaf(s.radius,s.radius,-dot(closest,closest));
    if (!(radial >= 0)) return false;
    const float half = sqrtf(radial/a);
    float t = center_t-half;
    if (t < r.minimum || t > maximum) t = center_t+half;
    if (!isfinite(t) || t < r.minimum || t > maximum) return false;
    h.t=t; h.u=0; h.v=0;
    return true;
}
}

namespace fp32 {
enum class AlphaFilter { constant, procedural, nearest, bilinear };
struct AlphaTexture {
    AlphaFilter filter;
    float red;
    int width, height;
    size_t offset;
};
struct AlphaMaterial {
    float opacity;
    int texture;
    float thin_ior; // Zero for ordinary coverage.
    unsigned null_bands;
};
struct ShadowSurface { int material, uv_index; }; // Negative UV index encodes a sphere.
struct TriangleUV { float2 a, b, c; };
// Texel-space affine coefficients, split on upload so nearest filtering can
// resolve which side of an integer edge a barycentric hit lies on using FP32.
struct TexelAxis { float origin, du, dv, origin_tail, du_tail, dv_tail; };
struct NearestUV { TexelAxis x,y; };
struct ShadowData {
    const ShadowSurface* surfaces;
    const TriangleUV* uvs;
    const NearestUV* nearest_uvs;
    const AlphaMaterial* materials;
    const AlphaTexture* textures;
    const float* texels;
};
struct GeometryView {
    const Triangle* triangles;
    const Sphere* spheres;
    ShadowData shadow;
    const int* shape_index; // Original object ID to the packed BVH primitive.
};

__device__ inline int nearest_texel(const TexelAxis& a, float u, float v, int period) {
    const float p = u*a.du, q = v*a.dv;
    const float x = fmaf(v,a.dv,fmaf(u,a.du,a.origin));
    const float edge = nearbyintf(x);
    const float scale = fabsf(a.origin)+fabsf(p)+fabsf(q)+1;
    float cell = floorf(x);
    if (fabsf(x-edge) <= 4*1.192092896e-7f*scale) {
        // Cancel the large integer first, then restore product/sum roundoff.
        const float d = a.origin-edge;
        const float s = d+p, b = s-d;
        const float sum_error = (d-(s-b))+(p-b);
        const float tail = fmaf(v,a.dv_tail,fmaf(u,a.du_tail,a.origin_tail))
                         + fmaf(u,a.du,-p) + fmaf(v,a.dv,-q) + sum_error;
        const bool below = (s+q)+tail < 0;
        int i = int(fmodf(edge,float(period)));
        if (below) --i;
        return (i+period)%period;
    }
    if (cell >= 0 && cell < period) return int(cell);
    const int i = int(fmodf(cell,float(period)));
    return (i+period)%period;
}

__device__ inline float2 shadow_uv(const ShadowData& data, int index, const Sphere* spheres,
                                   const Ray& ray, const Hit& hit) {
    if (index >= 0) {
        const auto& uv = data.uvs[index];
        // Interpolate from one corner. Equal corner coordinates then contribute
        // an exact zero, even when the UV lies one ULP from a texel boundary.
        return {fmaf(hit.v,uv.c.x-uv.a.x,fmaf(hit.u,uv.b.x-uv.a.x,uv.a.x)),
                fmaf(hit.v,uv.c.y-uv.a.y,fmaf(hit.u,uv.b.y-uv.a.y,uv.a.y))};
    }
    const auto& s = spheres[~index];
    const V p = sub(translate(ray.origin,ray.direction,hit.t), translate(s.center,s.velocity,ray.time));
    const float length = norm3df(p.x,p.y,p.z);
    const float ny = length > 0 ? p.y/length : 0;
    constexpr float pi = 3.14159265358979323846f;
    return {0.5f + atan2f(p.z,p.x)/(2*pi), 0.5f + asinf(fminf(1,fmaxf(-1,ny)))/pi};
}

// Match Texture::value at LOD zero, including repeating UVs and flipped image rows.
__device__ inline float sample_alpha(const AlphaTexture& t, const float* texels, float2 uv) {
    if (t.filter == AlphaFilter::procedural)
        return t.red*(0.7f + 0.3f*sinf(uv.x*37 + sinf(uv.y*19)));
    const float u = uv.x-floorf(uv.x), v = uv.y-floorf(uv.y);
    const int w = t.width, h = t.height;
    const float* pixels = texels+t.offset;
    if (t.filter == AlphaFilter::nearest) {
        const int x = min(w-1,int(u*w)), y = h-1-min(h-1,int(v*h));
        return pixels[y*w+x];
    }
    const float x = u*w-0.5f, y = (1-v)*h-0.5f;
    const int ix = int(floorf(x)), iy = int(floorf(y));
    const float fx = x-ix, fy = y-iy;
    const int x0 = (ix+w)%w, x1 = (ix+1)%w;
    const int row0 = ((iy+h)%h)*w, row1 = ((iy+1)%h)*w;
    return (pixels[row0+x0]*(1-fx) + pixels[row0+x1]*fx)*(1-fy)
         + (pixels[row1+x0]*(1-fx) + pixels[row1+x1]*fx)*fy;
}

__device__ inline float surface_coverage(const ShadowData& data, const Sphere* spheres,
                                         ShadowSurface surface, AlphaMaterial m, const Ray& ray, const Hit& hit) {
    if (m.texture < 0) return m.opacity;
    const auto& t = data.textures[m.texture];
    if (t.filter == AlphaFilter::constant) return m.opacity*t.red;
    if (t.filter == AlphaFilter::nearest && surface.uv_index >= 0) {
        const auto& uv = data.nearest_uvs[surface.uv_index];
        const int x = nearest_texel(uv.x,hit.u,hit.v,t.width);
        const int y = t.height-1-nearest_texel(uv.y,hit.u,hit.v,t.height);
        return m.opacity*data.texels[t.offset+size_t(y)*t.width+x];
    }
    return m.opacity*sample_alpha(t, data.texels, shadow_uv(data,surface.uv_index,spheres,ray,hit));
}

__device__ inline float surface_alpha(const GeometryView& geo, const Ray& ray, const Hit& hit, unsigned band_bit) {
    const auto surface = geo.shadow.surfaces[hit.object];
    if (surface.material < 0) return 1;
    const auto m = geo.shadow.materials[surface.material];
    if ((m.null_bands & band_bit) != 0) return 0;
    const float coverage = surface_coverage(geo.shadow,geo.spheres,surface,m,ray,hit);
    if (m.thin_ior == 0) return coverage;
    const int shape = geo.shape_index[hit.object];
    V normal;
    if (shape >= 0) {
        const auto& t = geo.triangles[shape];
        normal = (t.b-t.a).cross(t.c-t.a).normalized();
    } else {
        const auto& s = geo.spheres[~shape];
        const V center = translate(s.center,s.velocity,ray.time);
        normal = translate(ray.origin-center,ray.direction,hit.t).normalized();
    }
    return coverage * thin_glass_reflectance(fabsf(normal.dot(ray.direction.normalized())),m.thin_ior);
}
}
