#pragma once
#include "scene/material.h"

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
