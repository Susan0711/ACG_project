#include "cpu/textures/texture.h"
#include <algorithm>
#include <cmath>

Vec3 Texture::sample_level(int level, UV uv) const {
    const Level* mip = level ? &lower_levels_[level - 1] : nullptr;
    const int w = mip ? mip->width : width, h = mip ? mip->height : height;
    const auto& texels = mip ? mip->pixels : pixels;
    const double x = (uv.u - std::floor(uv.u)) * w - 0.5;
    const double y = (1 - (uv.v - std::floor(uv.v))) * h - 0.5;
    const int ix = static_cast<int>(std::floor(x)), iy = static_cast<int>(std::floor(y));
    const double fx = x - ix, fy = y - iy;
    const auto row = [&](int j) {
        const int offset = ((j + h) % h) * w;
        return texels[offset + (ix + w) % w] * (1 - fx) + texels[offset + (ix + 1) % w] * fx;
    };
    return row(iy) * (1 - fy) + row(iy + 1) * fy;
}

Vec3 Texture::value(UV uv, double lod) const {
    if(type==Type::constant) return color;
    if(type==Type::procedural) {
        double f=0.7+0.3*std::sin(uv.u*37+std::sin(uv.v*19));
        return color*f;
    }
    if (filter_ != Filter::nearest) {
        lod = std::clamp(lod, 0.0, static_cast<double>(last_level()));
        const int level = static_cast<int>(lod);
        const double fraction = lod - level;
        const Vec3 finer = sample_level(level, uv);
        if (fraction == 0) return finer;
        return finer * (1 - fraction) + sample_level(level + 1, uv) * fraction;
    }
    double u=uv.u-std::floor(uv.u),v=uv.v-std::floor(uv.v);
    int x=std::min(width-1,static_cast<int>(u*width));
    int y=height-1-std::min(height-1,static_cast<int>(v*height));
    return pixels.at(static_cast<std::size_t>(y)*width+x);
}
