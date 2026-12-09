#include "cpu/path_integrator.h"
#include "cpu/materials/material.h"
#include "scene/material_reader.h"
#include "scene/world.h"
#include "scene/scene_loader.h"
#include "../scenes/ggx_furnace.h"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {
void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

bool close(double a, double b) {
    return std::isfinite(a) && std::isfinite(b)
           && std::abs(a - b) <= 1e-10 * std::max({1.0, std::abs(a), std::abs(b)});
}

bool close(Vec3 a, Vec3 b) {
    return close(a.x, b.x) && close(a.y, b.y) && close(a.z, b.z);
}

void check_json() {
    using Json = nlohmann::json;
    const Json base = {{"type", "principled"}, {"color", {0.8, 0.32, 0.12}}};
    const Material defaults = read_material(base, ".");
    check(defaults.kind == Kind::principled && defaults.has_continuous_bsdf()
          && defaults.metallic == 0 && defaults.roughness == 0.5, "JSON defaults or direct-light eligibility");
    const Json textured = {{"type", "principled"}, {"texture", "test_colors.ppm"},
                           {"metallic", 0.7}, {"roughness", 0.35}};
    const Material loaded = read_material(textured, "assets");
    check(loaded.texture && loaded.metallic == 0.7 && loaded.roughness == 0.35
          && close(loaded.albedo({0.25, 0.25}).x, 0.21586050011389926), "Textured principled JSON");
    for (const auto key : {"metallic", "roughness"}) {
        for (const Json& invalid : {Json(-0.1), Json(1.1), Json("0.5")}) {
            Json entry = base;
            entry[key] = invalid;
            bool rejected = false;
            try { read_material(entry, "."); } catch (const std::runtime_error&) { rejected = true; }
            check(rejected, "Invalid metallic or roughness accepted");
        }
    }
}

void check_material_maps() {
    const std::filesystem::path path = "scene/principled_maps.json";
    World world = load_scene_file(path);
    std::ifstream input(path);
    const auto panel = nlohmann::json::parse(input).at("materials").at("panel");
    auto defaults = panel;
    defaults.erase("normal_map_enabled");
    defaults.erase("roughness_map_enabled");
    const auto mapped = read_material(defaults, path.parent_path());
    check(mapped.normal_map && mapped.roughness_map, "Supplying map paths enables both maps by default");
    for (bool normals : {false, true}) {
        for (bool roughness : {false, true}) {
            auto entry = panel;
            entry["normal_map_enabled"] = normals;
            entry["roughness_map_enabled"] = roughness;
            const auto material = read_material(entry, path.parent_path());
            world.materials.at(0) = material;
            const RenderScene scene(world);
            for (double v : {0.25, 0.75}) {
                // Texel 2 of the ridge map encodes (184,127,240) with max value 254.
                const double u = 2.5 / 64;
                const Ray incident{{2*u - 1, 1, 2*v - 1}, {0,-1,0}};
                HitRecord hit;
                check(scene.intersect(incident, 0, 2, hit), "Hit the mapped quad");
                const Vec3 expected_n = normals ? Vec3{57,113,0}.normalized() : Vec3{0,1,0};
                const double expected_r = roughness ? (v < 0.5 ? 0.2 : 0.75) : 0.35;
                check(close(hit.uv.u, u) && close(hit.uv.v, v) && close(hit.normal, expected_n)
                      && close(hit.outward_normal, {0,1,0}) && close(material.roughness_at(hit.uv), expected_r),
                      "Independent switches, linear texels and UV orientation");

                Material reference = material;
                reference.normal_map.reset();
                reference.roughness_map.reset();
                reference.roughness = expected_r;
                HitRecord expected_hit = hit;
                expected_hit.normal = expected_n;
                Sampler rng{42}, reference_rng{42};
                for (int i = 0; i < 256; ++i) {
                    const auto s = sample_bsdf(material, incident, hit, rng);
                    const auto ref = sample_bsdf(reference, incident, expected_hit, reference_rng);
                    const auto e = evaluate_bsdf(material, incident, hit, s.direction);
                    const auto ref_eval = evaluate_bsdf(reference, incident, expected_hit, s.direction);
                    check(close(s.direction, ref.direction) && close(s.weight, ref.weight)
                          && close(s.pdf, e.pdf) && close(e.pdf, ref_eval.pdf) && close(e.value, ref_eval.value),
                          "Mapped BSDF evaluation and sampling use the same normal and local GGX roughness");
                }
            }
        }
    }
}

void check_uv_frames() {
    Triangle tri{{0,0,0},{0,0,1},{1,0,0},0,{0,0},{0,1},{1,0}};
    const Ray ray{{0.25,1,0.25},{0,-1,0}};
    HitRecord hit;
    check(tri.intersect(ray, 0, 2, hit), "Hit UV triangle");
    const Vec3 local = Vec3{1,2,3}.normalized();
    check(close(tri.mapped_normal(hit, local), {local.x,local.z,local.y}), "Positive U and V orientation");
    tri.tc.u = -1;
    check(close(tri.mapped_normal(hit, local), {-local.x,local.z,local.y}), "Mirrored U preserves V");
    HitRecord back;
    check(tri.intersect({{0.25,-1,0.25},{0,1,0}}, 0, 2, back)
          && close(tri.mapped_normal(back, local), {local.x,-local.z,-local.y}), "Orient the back face once");
    tri.has_complete_uvs = false;
    check(close(tri.mapped_normal(hit, local), hit.normal), "Incomplete OBJ UVs preserve the shading normal");
    tri.has_complete_uvs = true;
    tri.tc.u = 0;
    check(close(tri.mapped_normal(hit, local), hit.normal), "Degenerate UV frame falls back");

    const Sphere sphere{{0,0,0}, 1};
    check(sphere.intersect({{2,0,0},{-1,0,0}}, 0, 2, hit)
          && close(sphere.mapped_normal(hit, local), {local.z,local.y,local.x}), "Longitude and latitude frame");
    check(sphere.intersect({{0,2,0},{0,-1,0}}, 0, 2, hit)
          && close(sphere.mapped_normal(hit, local), hit.normal), "Sphere pole keeps a finite normal");
}

void check_endpoints(Material material, const Ray& ray, const HitRecord& hit) {
    // At normal incidence and roughness 1, D=1/pi, G=1 and Fresnel equals F0.
    material.roughness = 1;
    const Vec3 dielectric = (material.color * 0.96 + Vec3{0.01, 0.01, 0.01}) * (1 / pi);
    material.metallic = 0;
    check(close(evaluate_bsdf(material,ray,hit,hit.normal).value,dielectric),
          "Normal-incidence dielectric response");
    material.metallic = 1;
    const auto conductor = evaluate_bsdf(material,ray,hit,hit.normal).value;
    check(conductor.x > material.color.x/(4*pi) && conductor.x > conductor.y && conductor.y > conductor.z,
          "Rough conductor gains reflected energy and retains channel ordering");
    material.roughness = 0;
    const auto sharp = evaluate_bsdf(material, ray, hit, hit.normal);
    const Vec3 peak_error = sharp.value*(1/sharp.pdf)-material.color;
    check(std::abs(sharp.pdf * (4*pi*1e-6)-1)<1e-4 && peak_error.dot(peak_error)<1e-8,
          "Sharp GGX peak stays finite at the roughness floor");
    std::cout << "Roughness 0, normal-incidence metal: PDF=" << sharp.pdf << " weight_r="
              << sharp.value.x / sharp.pdf << '\n';
}

void check_samples(Material material, const HitRecord& hit) {
    Sampler rng{42};
    double max_pdf_error = 0;
    for (double metallic : {0.0, 0.5, 1.0}) {
        for (double roughness : {0.0, 1e-6, 0.35, 1.0}) {
            material.metallic = metallic;
            material.roughness = roughness;
            for (double view_cosine : {1.0, 0.6, 1e-8}) {
                const Ray ray{{}, {std::sqrt(1 - view_cosine * view_cosine), 0, -view_cosine}};
                int valid = 0;
                for (int i = 0; i < 512; ++i) {
                    const auto s = sample_bsdf(material, ray, hit, rng);
                    const auto e = evaluate_bsdf(material, ray, hit, s.direction);
                    check(!s.delta && close(s.direction.dot(s.direction), 1) && finite(s.weight)
                          && finite(e.value) && std::isfinite(s.pdf) && s.pdf >= 0
                          && close(s.pdf, e.pdf), "Invalid sample or inconsistent mixture PDF");
                    max_pdf_error = std::max(max_pdf_error, std::abs(s.pdf - e.pdf));
                    const double cosine = hit.normal.dot(s.direction);
                    if (cosine <= 0) {
                        check(s.pdf == 0 && close(s.weight, {}) && close(e.value, {}), "Below-surface sample");
                    } else {
                        ++valid;
                        check(s.pdf > 0 && close(s.weight, e.value * (cosine / e.pdf)),
                              "Sample weight must use the full BSDF and mixture PDF");
                    }
                }
                check(valid > 0, "No valid samples for this material/view");
            }
        }
    }
    std::cout << "Maximum sample/evaluation PDF difference=" << max_pdf_error << '\n';
}

void check_sampling_distribution(Material material, const Ray& ray, const HitRecord& hit) {
    // Count all draws, including rejected ones. For a normal view the reflected
    // direction is inside the 60-degree cone when the GGX half-angle is below 30 degrees.
    material.metallic = 0.5;
    material.roughness = 0.75;
    const double alpha = material.roughness * material.roughness;
    const double ggx_cone = 1 / (1 + 3 * alpha * alpha);
    // For a normal view, p_GGX(wi) = D(h)/4. At 60 degrees, (n.h)^2 = 3/4.
    const auto boundary = evaluate_bsdf(material, ray, hit, {std::sqrt(0.75), 0, 0.5});
    const double boundary_ggx_pdf = alpha * alpha / (4 * pi * std::pow(0.25 + 0.75 * alpha * alpha, 2));
    const double p_spec = (boundary.pdf-0.5/pi)/(boundary_ggx_pdf-0.5/pi);
    check(p_spec>0 && p_spec<0.75,"Energy compensation allocates samples to the broad lobe");
    const double expected = (1-p_spec)*0.75 + p_spec*ggx_cone;
    Sampler rng{17};
    int inside = 0;
    constexpr int count = 32768;
    for (int i = 0; i < count; ++i) {
        const auto sample = sample_bsdf(material, ray, hit, rng);
        if (sample.direction.z >= 0.5) ++inside;
    }
    const double observed = double(inside) / count;
    check(std::abs(observed - expected) < 0.012, "Direction frequencies disagree with mixture PDF");
    std::cout << "Cone probability: observed=" << observed << " expected=" << expected << '\n';
}

Vec3 integrate_hemisphere(const Material& material, double cosine) {
    // Midpoint quadrature in NDF half-vector coordinates, independent of the
    // renderer's mixture sampler. The coordinate transform resolves sharp peaks.
    const Vec3 view{std::sqrt(1-cosine*cosine),0,cosine};
    const Ray ray{{},view*-1};
    HitRecord hit;
    hit.set(ray,0,{0,0,1},0);
    const double alpha = std::max(0.001,material.roughness*material.roughness);
    constexpr int rows = 1024, columns = 256;
    Vec3 sum{};
    for (int y=0; y<rows; ++y) for (int x=0; x<columns; ++x) {
        const double u = (y+0.5)/rows, phi = 2*pi*(x+0.5)/columns;
        const double nh = std::sqrt((1-u)/(1+(alpha*alpha-1)*u));
        const double sine = std::sqrt(1-nh*nh);
        const Vec3 half{sine*std::cos(phi),sine*std::sin(phi),nh};
        const double vh = view.dot(half);
        const Vec3 light = half*(2*vh)-view;
        if (vh <= 0 || light.z <= 0) continue;
        const double d = 1+(alpha*alpha-1)*nh*nh;
        const double density = alpha*alpha*nh/(4*pi*d*d*vh);
        sum = sum + evaluate_bsdf(material,ray,hit,light).value*(light.z/density);
    }
    return sum*(1.0/(rows*columns));
}

void check_multiscatter_energy() {
    Material metal;
    metal.kind = Kind::principled;
    metal.metallic = 1;
    metal.color = {1,1,1};
    for (double roughness : {0.05,0.25,0.5,0.75,1.0}) {
        metal.roughness = roughness;
        for (double cosine : {1.0,0.6,0.25}) {
            const Vec3 integral = integrate_hemisphere(metal,cosine);
            check(std::abs(integral.x-1)<0.02,"Independent quadrature of lossless metal");
            std::cout << "quadrature roughness=" << roughness << " cosine=" << cosine
                      << " energy=" << integral.x << '\n';
        }
    }
    metal.color = {0.8,0.32,0.12};
    metal.roughness = 0.75;
    const Vec3 colored = integrate_hemisphere(metal,0.6);
    std::cout << "Colored metal quadrature RGB=" << colored.x << ',' << colored.y << ',' << colored.z << '\n';
    check(colored.x<1 && colored.x>colored.y && colored.y>colored.z && colored.z>0,
          "Colored metal preserves absorption and channel ordering");
    World world;
    auto environment = std::make_shared<Environment>();
    environment->width=4; environment->height=2;
    environment->pixels.assign(8,{1,1,1}); environment->prepare();
    world.lights.hdr=environment; world.materials={metal};
    world.scene.objects.emplace_back(Triangle{{-10,-10,0},{10,-10,0},{0,10,0},0});
    const Ray ray{{0,0,1},{-0.8,0,-0.6}};
    HitRecord hit;
    hit.set(ray,0,{0,0,1},0);
    const Vec3 light = Vec3{0.3,0.2,1}.normalized();
    const Vec3 value = evaluate_bsdf(metal,ray,hit,light).value;
    const Vec3 reciprocal = evaluate_bsdf(metal,{{},light*-1},hit,ray.direction*-1).value;
    check(close(value,reciprocal),"Compensated metal is reciprocal");
    for (auto mode : {SamplingMode::bsdf,SamplingMode::nee,SamplingMode::mis}) {
        Sampler rng{41};
        Vec3 mean{};
        const RenderScene scene(world);
        constexpr int count=131072;
        for (int i=0; i<count; ++i) mean=mean+integrate(scene,ray,rng,1,mode)*(1.0/count);
        const Vec3 error = mean-colored;
        check(error.dot(error)<0.02*0.02,"Metal BSDF/NEE/MIS and quadrature agree");
        std::cout << "Metal mode=" << static_cast<int>(mode) << " RGB=" << mean.x << ','
                  << mean.y << ',' << mean.z << '\n';
    }
    Material coat = metal;
    coat.kind=Kind::coated;
    coat.coat_roughness=0.4;
    coat.coat_thickness=1;
    const Vec3 clear = integrate_hemisphere(coat,0.6);
    coat.coat_absorption={0,0.5,1};
    const Vec3 absorbing = integrate_hemisphere(coat,0.6);
    std::cout << "Coated metal clear RGB=" << clear.x << ',' << clear.y << ',' << clear.z
              << " absorbing RGB=" << absorbing.x << ',' << absorbing.y << ',' << absorbing.z << '\n';
    check(clear.x<=1.01 && clear.y<=1.01 && clear.z<=1.01 &&
          absorbing.x==clear.x && absorbing.y<clear.y && absorbing.z<clear.z,
          "Coated metallic substrate retains energy bounds and absorption");
}
}

int main() {
    try {
        check_json();
        check_material_maps();
        check_uv_frames();
        Material material{Kind::principled, {0.8, 0.32, 0.12}};
        const Ray ray{{0, 0, 1}, {0, 0, -1}};
        HitRecord hit;
        hit.set(ray, 1, {0, 0, 1}, 0);
        check_endpoints(material, ray, hit);
        check_samples(material, hit);
        check_sampling_distribution(material, ray, hit);
        check_ggx_furnace(render);
        check_multiscatter_energy();
        std::cout << "PASS JSON, metallic endpoints, roughness floor, sampling weights and PDFs\n";
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
