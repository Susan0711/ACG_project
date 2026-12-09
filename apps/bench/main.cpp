#include "bvh_compare.h"
#include "scene/scene_loader.h"
#include <exception>
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "Usage: bvh_compare <scene.json>\n";
        return 1;
    }
    try {
        const World world = load_scene_file(argv[1]);
        return compare_bvh(world);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
