cmake_minimum_required(VERSION 3.16)
project(forest_creek_cabin LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(MSVC)
  add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:/W4;/permissive->")
else()
  add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:-Wall;-Wextra;-Wpedantic>")
endif()

find_package(Threads REQUIRED)
add_library(geometry src/core/geometry.cpp)
target_include_directories(geometry PUBLIC src)
target_compile_features(geometry PUBLIC cxx_std_17)

add_library(acceleration src/accel/bvh_sah.cpp)
target_link_libraries(acceleration PUBLIC geometry)

add_library(scene_runtime
  src/scene/world.cpp src/scene/camera.cpp src/scene/environment.cpp src/scene/texture.cpp)
target_link_libraries(scene_runtime PUBLIC acceleration)

add_library(textures src/cpu/textures/texture.cpp)
target_link_libraries(textures PUBLIC scene_runtime)

add_library(materials src/cpu/materials/material.cpp)
target_link_libraries(materials PUBLIC textures)

add_library(film src/film/film.cpp)
target_include_directories(film PUBLIC src)

add_library(scene_input src/scene/assets.cpp src/scene/scene_loader.cpp src/scene/material_reader.cpp)
target_include_directories(scene_input SYSTEM PRIVATE src/common/third_party)
target_link_libraries(scene_input PUBLIC scene_runtime)

add_library(tracer
  src/cpu/render.cpp src/cpu/path_integrator.cpp src/cpu/direct_lighting.cpp src/cpu/surface.cpp
  src/cpu/camera.cpp src/cpu/medium.cpp src/cpu/lighting/environment.cpp src/cpu/lighting/lights.cpp)
target_link_libraries(tracer PUBLIC materials scene_runtime film PRIVATE Threads::Threads)

add_executable(normal_preview apps/offline/normal_main.cpp)
target_link_libraries(normal_preview PRIVATE geometry)
add_executable(path_tracer apps/offline/main.cpp apps/offline/options.cpp)
target_link_libraries(path_tracer PRIVATE scene_input tracer)

add_executable(bvh_compare EXCLUDE_FROM_ALL apps/bench/main.cpp tests/parity/bvh_compare.cpp)
target_include_directories(bvh_compare PRIVATE tests/parity)
target_link_libraries(bvh_compare PRIVATE scene_input tracer)

option(ACG_VIEWER "Build the Q9 interactive viewer (planned)" OFF)
if(ACG_VIEWER)
  message(FATAL_ERROR "The Q9 viewer is reserved for milestone M2. Its interactive frontend is not implemented yet.")
endif()

option(ACG_CUDA "Build the CUDA wavefront renderer" OFF)
if(ACG_CUDA)
  enable_language(CUDA)
  add_library(cuda_bvh src/accel/traversal.cu)
  set_target_properties(cuda_bvh PROPERTIES CUDA_STANDARD 17 CUDA_STANDARD_REQUIRED ON)
  target_compile_options(cuda_bvh PRIVATE "$<$<COMPILE_LANGUAGE:CUDA>:--fmad=false>")
  target_link_libraries(cuda_bvh PUBLIC acceleration)
  add_library(wavefront
    src/gpu/renderer.cu src/gpu/device_scene.cu
    src/gpu/kernels/generate.cu src/gpu/kernels/intersect.cu src/gpu/kernels/shade.cu
    src/gpu/kernels/shadow.cu src/gpu/kernels/accumulate.cu)
  set_target_properties(wavefront PROPERTIES CUDA_STANDARD 17 CUDA_STANDARD_REQUIRED ON)
  target_compile_options(wavefront PRIVATE "$<$<COMPILE_LANGUAGE:CUDA>:--fmad=false>")
  target_link_libraries(wavefront PUBLIC film cuda_bvh PRIVATE scene_runtime)
  target_compile_definitions(path_tracer PRIVATE ACG_CUDA=1)
  target_link_libraries(path_tracer PRIVATE wavefront)
endif()

include(CTest)
if(BUILD_TESTING)
  include(tests/targets.cmake)
endif()
