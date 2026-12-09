#include "cpu/path_integrator.h"
#include "cpu/materials/material.h"
#include "cpu/direct_lighting.h"
#include "scene/assets.h"
#include "scene/scene_loader.h"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
void require(bool condition,const char* message) {
    if(!condition) throw std::runtime_error(message);
}

void check_obj_corner_normals() {
    Scene mesh;
    load_obj(mesh, "tests/scenes/corner_normals.obj", 0);
    const Ray ray{{0.5,0,1}, {0,0,-1}};
    HitRecord hits[4];
    require(mesh.objects.size() == 4, "Load all normal assignments");
    for (int i = 0; i < 4; ++i) {
        const auto& face = std::get<Triangle>(mesh.objects[i]);
        require(face.intersect(ray, 0, 2, hits[i]), "Hit the shared edge");
    }
    const Vec3 midpoint = Vec3{0,0.6,1.8}.normalized();
    require(hits[0].normal.dot(midpoint) > 1-1e-12 && hits[1].normal.dot(midpoint) > 1-1e-12,
            "Shared corner normals interpolate continuously across a fold");
    require(hits[0].outward_normal.z == 1 && hits[1].outward_normal.y > 0.7,
            "Both faces keep their own geometric normal");
    require(hits[2].normal.dot(hits[2].outward_normal) > 1-1e-12 && hits[2].normal.dot(midpoint) < 0.95,
            "Distinct corner indices preserve a hard edge at the same positions");
    require(hits[3].normal.dot(hits[3].outward_normal) > 1-1e-12,
            "A face with incomplete normal indices uses its geometric normal");
    HitRecord back;
    require(std::get<Triangle>(mesh.objects[0]).intersect({{0.5,0,-1},{0,0,1}}, 0, 2, back)
            && !back.front_face && back.normal.dot(midpoint) < -1+1e-12 && back.outward_normal.z == 1,
            "Back-face shading keeps geometric sidedness");
}

void check_rock_texture() {
    const World world = load_scene_file("scene/forest.json");
    require(world.scene.objects.size() == 8, "Rock mesh must have eight faces");
    const Material& stone = world.materials.at(0);
    require(stone.texture && stone.texture->type == Texture::Type::image, "Bind rock image to its material");
    Vec3 first_color{};
    bool have_variation = false;
    for (std::size_t i = 0; i < world.scene.objects.size(); ++i) {
        const auto& face = std::get<Triangle>(world.scene.objects[i]);
        const double uv_area = (face.tb.u - face.ta.u) * (face.tc.v - face.ta.v)
                             - (face.tc.u - face.ta.u) * (face.tb.v - face.ta.v);
        require(std::abs(uv_area) > 0, "Each rock face needs a nondegenerate UV triangle");
        const Vec3 center = (face.a + face.b + face.c) * (1.0 / 3);
        const Vec3 normal = (face.b - face.a).cross(face.c - face.a).normalized();
        HitRecord hit;
        require(face.intersect({center + normal, normal * -1}, 0, 2, hit), "Hit face center");
        require(hit.material_id == 0, "Rock face refers to stone");
        const Vec3 color = world.materials.at(hit.material_id).albedo(hit.uv);
        if (i == 0) first_color = color;
        if (color.x != first_color.x || color.y != first_color.y || color.z != first_color.z)
            have_variation = true;
    }
    require(have_variation, "Different face centers must sample different colors on the rock");
}

void check_motion_scene() {
    const World world = load_scene_file("scene/motion_blur.json");
    require(world.camera.shutter_open == 0 && world.camera.shutter_close == 1, "Load shutter interval");
    require(world.scene.objects.size() == 8, "Load all faces of the moving OBJ");
    for (const auto& object : world.scene.objects) {
        const Vec3 velocity = std::get<Triangle>(object).velocity;
        require(velocity.x == 1.6 && velocity.y == 0 && velocity.z == 0, "Every face inherits world velocity");
    }
    const Ray start{{-0.65,0.3,3}, {0,0,-1}, 0};
    HitRecord reference;
    require(world.scene.intersect(start, 0, 10, reference), "Hit initial rock");
    for (auto backend : {Acceleration::linear, Acceleration::bvh}) {
        const RenderScene scene(world, backend);
        for (double time : {0.0, 0.5, 1.0}) {
            Ray ray = start;
            ray.time = time;
            ray.origin.x += 1.6 * time;
            HitRecord hit;
            require(scene.intersect(ray, 0, 10, hit), "Hit translated OBJ throughout the shutter");
            require(std::abs(hit.t - reference.t) < 1e-12 && hit.time == time &&
                    std::abs(hit.uv.u - reference.uv.u) < 1e-12 && std::abs(hit.uv.v - reference.uv.v) < 1e-12,
                    "Translation preserves depth and UV at the corresponding surface point");
            require(scene.shadow_transmittance(ray, 10) == 0, "Moving OBJ casts a shadow at ray.time");
        }
        Ray vacated = start;
        vacated.time = 1;
        require(scene.shadow_transmittance(vacated, 10) == 1, "Moving OBJ vacates its initial position");
    }
}

void check_json_environment() {
    const World base = load_scene_file("scene/hdr_environment.json");
    const World turned = load_scene_file("tests/scenes/hdr_quarter_turn.json");
    require(base.lights.hdr && turned.lights.hdr, "Bind PFM relative to each scene file");
    require(base.lights.hdr->intensity == 1 && base.lights.hdr->rotation == 0, "Unscaled, unrotated demo");
    require(turned.lights.points.size() == 1 && turned.scene.objects.size() == 2,
            "Point and area lights can coexist with an environment");

    const Vec3 sun{-0.403, 0.796, 0.451};
    const Vec3 turned_sun{-sun.z, sun.y, sun.x};
    const auto original = base.lights.escape(sun);
    const auto rotated = turned.lights.escape(turned_sun);
    require(original.radiance.x > 10 && rotated.radiance.x == 2 * original.radiance.x &&
            rotated.pdf == original.pdf && turned.lights.escape(sun).radiance.x < 1,
            "Rotation moves the bright patch; intensity scales radiance");
    const auto a = base.lights.hdr->sample(0.42, 0.36, 0.57);
    const auto b = turned.lights.hdr->sample(0.42, 0.36, 0.57);
    require(std::abs(b.direction.x + a.direction.z) < 1e-12 && b.direction.y == a.direction.y &&
            std::abs(b.direction.z - a.direction.x) < 1e-12 && b.pdf == turned.lights.hdr->pdf(b.direction) &&
            b.radiance.x == turned.lights.escape(b.direction).radiance.x,
            "Direct samples and escaping rays agree after a 90-degree turn");
}

void check_json_lens_and_alpha() {
    const Camera camera = load_scene_file("scene/depth_of_field.json").camera;
    require(camera.lens_radius == 0.35 && camera.focus_distance == 3.6, "Load lens and focus distance");
    const World world = load_scene_file("scene/alpha_shadow.json");
    const auto leaf_id = std::get<Triangle>(world.scene.objects.front()).material_id;
    const auto& leaf = world.materials.at(leaf_id);
    require(leaf.opacity_map && leaf.opacity == 1, "Load leaf coverage relative to the scene file");
    // The quad maps U to +X and V to +Z. Start just below the leaf and above the receiver.
    const RenderScene scene(world);
    double lowest = 1, highest = 0;
    for (int i = 0; i < leaf.opacity_map->width; ++i) {
        const UV uv{(i + 0.5) / leaf.opacity_map->width, 0.51};
        const Ray ray{{-1.5 + 2 * uv.u, 0.1, -1 + 2 * uv.v}, {0,1,0}};
        const double transmission = scene.shadow_transmittance(ray, 1);
        require(std::abs(transmission - (1 - leaf.alpha(uv))) < 1e-12, "Shadow follows loaded mask UVs");
        lowest = std::min(lowest, transmission);
        highest = std::max(highest, transmission);
    }
    require(lowest < 0.1 && highest > 0.9, "Mask has both leaf and uncovered parts");
}

Vec3 ground_center_direct_light(const World& world) {
    const RenderScene scene(world);
    const Ray ray = scene.camera().generate(0.5, 0.5, double(world.film_size.width) / world.film_size.height);
    HitRecord ground;
    require(scene.intersect(ray, 0, std::numeric_limits<double>::infinity(), ground),
            "Camera center ray hits the ground");
    require(ground.position.dot(ground.position) < 1e-20, "Measure direct light at the ground origin");
    Sampler rng{1};
    return direct_lighting(scene, ray, ground, scene.material(ground), rng, SamplingMode::nee);
}

void check_volume_alpha_shadow() {
    World world = load_scene_file("scene/volume_alpha_shadow.json");
    World clear = world;
    clear.medium.density = 0;
    const Vec3 baseline = ground_center_direct_light(clear);
    require(std::min({baseline.x, baseline.y, baseline.z}) > 0, "Unobstructed ground receives direct light");
    std::cout << std::setprecision(12) << "fog thickness=0 direct_r=" << baseline.x << " ratio=1\n";

    const auto check_thickness = [&](double thickness) {
        const Vec3 light = ground_center_direct_light(world);
        const Vec3 ratio{light.x / baseline.x, light.y / baseline.y, light.z / baseline.z};
        const double expected = std::exp(-0.2 * thickness);
        const Vec3 error = ratio - Vec3{expected, expected, expected};
        require(error.dot(error) < 1e-24, "Ground direct light follows Beer-Lambert attenuation");
        std::cout << "fog thickness=" << thickness << " direct_r=" << light.x << " ratio=" << ratio.x << '\n';
    };
    check_thickness(2);
    world.medium.bounds.hi.y += 2;
    check_thickness(4);
}

int main() {
    try {
        check_obj_corner_normals();
        check_rock_texture();
        check_motion_scene();
        check_json_environment();
        check_json_lens_and_alpha();
        check_volume_alpha_shadow();
        HitRecord hit;
        Triangle triangle{{0,0,0},{1,0,0},{0,1,0},0};
        require(triangle.intersect({{0.25,0.5,1},{0,0,-1}},0,2,hit),"UV triangle hit");
        require(hit.uv.u==0.25 && hit.uv.v==0.5,"Barycentric UV");
        Sphere sphere{{0,0,0},1,0};
        require(sphere.intersect({{2,0,0},{-1,0,0}},0,3,hit) && hit.uv.u==0.5 && hit.uv.v==0.5,"Sphere UV");
        Texture texture;
        texture.load("assets/test_colors.ppm");
        require(std::abs(texture.value({0.25,0.25}).x-0.2158605)<1e-6,"sRGB decode and bottom origin");
        require(texture.value({1.25,-0.75}).x==texture.value({0.25,0.25}).x,"Repeat addressing");
        require(texture.value({0.25,0.75}).x==1,"Top row orientation");
        Scene mesh;
        Transform transform;
        transform.scale={2,3,4}; transform.translation={1,2,3};
        load_obj(mesh,"assets/rock.obj",4,transform);
        require(mesh.objects.size()==8,"OBJ face count and negative indices");
        auto first=std::get<Triangle>(mesh.objects[0]);
        require(first.a.x==-1 && first.a.y==2 && first.a.z==3,"OBJ transformed vertex");
        Vec3 n=transform.normal({1,1,0});
        require(std::abs(n.x/n.y-1.5)<1e-12,"Inverse transpose normal");
        Scene indices;
        load_obj(indices,"assets/index_cases.obj",0);
        require(indices.objects.size()==2,"OBJ slash forms and negative vt/vn");
        bool rejected=false;
        try { load_obj(indices,"assets/invalid_quad.obj",0); }
        catch(const std::exception&) { rejected=true; }
        require(rejected && indices.objects.size()==2,"Reject polygon transactionally");
        Material textured{Kind::diffuse,{1,1,1},1.5,std::make_shared<Texture>(texture)};
        const Ray texture_ray{{0.25,0.25,1},{0,0,-1}};
        require(triangle.intersect(texture_ray,0,2,hit),"Hit textured triangle from the front");
        Sampler sampler{1};
        auto sampled=sample_bsdf(textured,texture_ray,hit,sampler);
        require(sampled.weight.x==textured.albedo(hit.uv).x,"BSDF shares textured albedo");
        const auto evaluation = evaluate_bsdf(textured, texture_ray, hit, sampled.direction);
        require(evaluation.pdf == sampled.pdf, "continuous eval and sample PDF agree");
        require(std::abs(evaluation.value.x * pi - sampled.weight.x) < 1e-12, "textured Lambertian eval");
        require(evaluate_bsdf(textured, {}, hit, {0,0,-1}).pdf == 0, "back hemisphere has no density");
        require(evaluate_bsdf({Kind::mirror}, {}, hit, {0,0,1}).pdf == 0, "mirror has no continuous density");
        World world;
        world.materials={{Kind::diffuse,{1,1,1},1.5},{Kind::emissive,{2,2,2},1.5}};
        world.scene.objects.push_back(Sphere{{0,0,0},1,0});
        // Huge unregistered overhead emitter catches diffuse samples.
        world.scene.objects.push_back(Triangle{{-100,-100,3},{0,100,3},{100,-100,3},1});
        RenderScene prepared(world);
        Vec3 on{},off{};
        for(int i=0;i<100;++i) {
            Sampler a{static_cast<std::uint64_t>(i)},b=a;
            Ray ray{{0,0,2},{0,0,-1}};
            on=on+integrate(prepared,ray,a,3,SamplingMode::nee);
            off=off+integrate(prepared,ray,b,3,SamplingMode::bsdf);
        }
        require(on.x>100 && on.x==off.x,"Unregistered emission survives non-delta hit");
        world.add_area({{0,4,0},{1,0,0},{0,0,1},{5,4,3}});
        const auto& linked=std::get<Triangle>(world.scene.objects.back());
        require(linked.light_id==0 && world.materials[linked.material_id].color.x==5,"Area binding");
        std::cout<<"PASS UV, color space, addressing, OBJ, transform, unregistered emission\n";
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n'; return 1;
    }
}
