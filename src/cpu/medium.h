#pragma once
#include "scene/medium.h"

inline constexpr double isotropic_phase_pdf = 1 / (4 * pi);
Vec3 sample_isotropic_direction(Sampler&);
