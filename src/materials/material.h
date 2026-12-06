#pragma once
#include "core/ray.h"
#include "textures/texture.h"
#include "core/sampling.h"
#include <memory>

enum class Kind { diffuse, mirror, glass, emissive, principled, coated, thin_glass };
enum class Wavelength { red = 650, green = 550, blue = 450 };  // Representative wavelengths in nm.
inline constexpr unsigned wavelength_bit(Wavelength band) {
    return band == Wavelength::red ? 1u : band == Wavelength::green ? 2u : 4u;
}
struct Material {
    Kind kind = Kind::diffuse;
    Vec3 color{0.75,0.75,0.75};
    double ior=1.5;
    std::shared_ptr<const Texture> texture{};
    double opacity=1;
    std::shared_ptr<const Texture> opacity_map{};
    double metallic = 0;
    double roughness = 0.5;
    std::shared_ptr<const Texture> normal_map{};
    std::shared_ptr<const Texture> roughness_map{};
    int toon_bands = 0;  // Diffuse only. Zero keeps the Lambertian cosine response.
    double cauchy_b = 0;  // Glass only, in square micrometers. ior is the index at 550 nm.
    double coat_weight = 1;
    double coat_ior = 1.5;
    double coat_roughness = 0.12;
    double coat_thickness = 0;  // Scene length units.
    Vec3 coat_absorption{};     // Inverse scene length, linear RGB.
    double ior_at(Wavelength) const;
    double roughness_at(UV uv) const { return roughness_map ? roughness_map->value(uv).x : roughness; }
    bool has_continuous_bsdf() const { return kind == Kind::diffuse || kind == Kind::principled || kind == Kind::coated; }
    bool is_emitter() const { return kind == Kind::emissive; }
    double alpha(UV uv) const;
    // Solid glass has no absorption in this model. A matched band passes straight through.
    bool is_null_interface(Wavelength band) const { return kind == Kind::glass && ior_at(band) == 1.0; }
    double interaction_alpha(const HitRecord&, const Ray&, Wavelength) const;
    Vec3 albedo(UV uv, double lod=0) const { return texture ? texture->value(uv, lod) : color; }
};
struct BSDFSample {
    Vec3 direction, weight;
    double pdf;
    bool delta;
};
double fresnel(double cosine,double eta_i,double eta_t);
BSDFSample sample_bsdf(const Material&,const Ray&,const HitRecord&,Sampler&, Wavelength = Wavelength::green);

// For continuous scattering, value is f and pdf is a density per steradian.
// Ideal mirror and dielectric events have discrete probabilities in BSDFSample.
struct BSDFEvaluation {
    Vec3 value{};
    double pdf = 0;
};
BSDFEvaluation evaluate_bsdf(const Material&, const Ray& incident, const HitRecord&, Vec3 direction);
