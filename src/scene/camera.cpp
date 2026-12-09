#include "scene/camera.h"
#include <stdexcept>

void Camera::validate() const {
    Vec3 forward=target-origin;
    if(!finite(origin) || !finite(target) || forward.dot(forward)==0 ||
       forward.normalized().cross({0,1,0}).dot(forward.normalized().cross({0,1,0}))<1e-12)
        throw std::runtime_error("Camera direction must be nonzero and not parallel to up");
    if(!std::isfinite(fov) || fov<=0 || fov>=179 || !std::isfinite(focus_distance) || focus_distance<=0 ||
       !std::isfinite(lens_radius) || lens_radius<0 || !std::isfinite(shutter_open) ||
       !std::isfinite(shutter_close) || shutter_close<shutter_open)
        throw std::runtime_error("Invalid camera FOV, focus, lens radius or shutter interval");
}
