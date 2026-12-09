#pragma once
#include "scene/world.h"
#include <filesystem>

World load_scene_file(const std::filesystem::path& path);
