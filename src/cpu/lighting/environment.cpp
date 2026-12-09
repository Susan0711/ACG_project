#include "cpu/lighting/environment.h"
#include <algorithm>

namespace {
double unit(double x) { return std::clamp(x,0.0,std::nextafter(1.0,0.0)); }
}
std::size_t Environment::cell(Vec3 direction) const {
    direction=direction.normalized();
    double phi=std::atan2(direction.z,direction.x)-rotation;
    double u=phi/(2*pi); u-=std::floor(u);
    double theta=std::acos(std::clamp(direction.y,-1.0,1.0));
    int x=std::min(width-1,static_cast<int>(u*width));
    int y=std::min(height-1,static_cast<int>(theta/pi*height));
    return static_cast<std::size_t>(y)*width+x;
}
Vec3 Environment::evaluate(Vec3 direction) const { return pixels.at(cell(direction))*intensity; }
double Environment::pdf(Vec3 direction) const {
    auto i=cell(direction);
    return probabilities.at(i)/solid_angle(static_cast<int>(i)/width);
}
EnvironmentSample Environment::sample(double select,double azimuth,double elevation) const {
    auto it=std::upper_bound(cdf.begin(),cdf.end(),unit(select));
    std::size_t i=std::min(static_cast<std::size_t>(it-cdf.begin()),cdf.size()-1);
    int x=static_cast<int>(i)%width,y=static_cast<int>(i)/width;
    double phi=2*pi*(x+unit(azimuth))/width+rotation;
    double c0=std::cos(pi*y/height),c1=std::cos(pi*(y+1)/height);
    double cosine=c0+(c1-c0)*std::clamp(elevation,1e-12,1-1e-12);
    double sine=std::sqrt(std::max(0.0,1-cosine*cosine));
    Vec3 direction{sine*std::cos(phi),cosine,sine*std::sin(phi)};
    return {direction,pixels[i]*intensity,probabilities[i]/solid_angle(y)};
}
