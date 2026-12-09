# ACG Track 1 · 路径追踪器

这是一个用 C++17 编写的离线渲染器。给定相机、三角网格、材质和光源，程序从相机穿过每个像素发出射线，追踪光在场景中的反射与折射，估计到达相机的光，再写成 PPM 图像。

**渲染流程**　读取 JSON、OBJ 和贴图 → 装配 `World` → 建立包围盒层次结构（BVH）→ 逐像素采样并追踪光路 → 对线性 RGB 取平均 → 写出 `path.ppm`。

从 Basic 版本回来看代码，可以先读[从一个像素读懂 A、B、C](docs/RENDERER_GUIDE.md)，再按下面的命令运行同一份场景。

## 构建与运行

从含有 `CMakeLists.txt`、`scene/` 和 `assets/` 的项目根目录开始。以下两套命令都构建 Release 版本，并用四个 CPU 线程运行同一份 `forest.json`。构建需要 CMake 3.16 或更高版本，以及支持 C++17 的编译器。JSON 解析库已随仓库提供。

首次从源码运行时，`cmake -S . -B ../tmp/acg-build/cpu` 根据项目配置生成构建文件，`cmake --build` 编译并链接出 `path_tracer`。之后只改 JSON、OBJ 或贴图时，直接用已有的可执行文件重新渲染即可。改了 C++ 源码再执行构建命令。

### Windows · PowerShell

将 CMake 和 MinGW-w64 的 `g++`、`mingw32-make` 加入 PATH 后运行以下命令。

```powershell
cmake -S . -B ../tmp/acg-build/cpu -G "MinGW Makefiles" -DCMAKE_CXX_COMPILER=g++ -DCMAKE_BUILD_TYPE=Release
cmake --build ../tmp/acg-build/cpu --target path_tracer --parallel
$scene = (Resolve-Path scene/forest.json).Path
Push-Location ../tmp/acg-build/cpu
.\path_tracer.exe --scene $scene --threads 4
Pop-Location
```

### macOS · 终端

首次配置可用 `xcode-select --install` 安装 Apple 命令行工具，安装完成后继续。已使用 Homebrew 的机器可用 `brew install cmake` 安装 CMake。[Apple 命令行工具](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools/) · [Homebrew 的 CMake 配方](https://formulae.brew.sh/formula/cmake)

```sh
cmake -S . -B ../tmp/acg-build/cpu -G "Unix Makefiles" -DCMAKE_CXX_COMPILER=clang++ -DCMAKE_BUILD_TYPE=Release
cmake --build ../tmp/acg-build/cpu --target path_tracer --parallel
scene_file="$PWD/scene/forest.json"
(cd ../tmp/acg-build/cpu && ./path_tracer --scene "$scene_file" --threads 4)
```

程序把 `path.ppm` 写入**运行时的工作目录**，所以上述命令的输出位置都是 `../tmp/acg-build/cpu/path.ppm`。再次运行前，先给该文件改名或换一个空目录。写入器遇到同名文件会报错并保留原文件。

| 命令行参数 | 用法 |
| --- | --- |
| `--scene <文件>` | 必填。从项目根目录运行时，`--scene forest.json` 会查找 `scene/forest.json`。带目录的路径按原样打开，JSON 内的网格和贴图路径始终相对于该 JSON 所在目录。 |
| `--width <像素>`、`--height <像素>` | 可选，每项为 1–16384 的整数。按轴覆盖场景的 `film.width`、`film.height`。若场景和命令行都省略某一轴，该轴取 256。 |
| `--spp <整数>` | 可选，每像素路径样本数，正整数，默认 64。相同尺寸下，提高 spp 会增加计算量，通常能降低采样噪声。 |
| `--threads <整数>` | 可选，范围 1–256，默认 1。线程分担图块，每个像素仍取相同数量的样本。 |
| `--mode <策略>` | 可选。`bsdf` 按材质采样方向，`nee` 显式采样光源，`mis` 对光源与材质两种采样的贡献加权。默认 `nee`。 |

以潮汐观测站为例，在上述运行命令中将文件名换成 `tidewatch.json`。以下两档均使用同一机位、16:9 画幅和默认随机种子。分辨率会参与相机射线计算，固定垂直视场角时，加宽画幅会扩大水平视野。

| 用途 | JSON 中的 film | 运行参数 | 实际采样 |
| --- | --- | --- | --- |
| 预览 | `{"width": 640, "height": 360}` | `--spp 16 --threads 12` | 640 × 360，每像素 16 次 |
| 1080p 成图 | 同上 | `--width 1920 --height 1080 --spp 128 --threads 12` | 1920 × 1080，每像素 128 次 |

日志中的 `render_seconds` 是 `render()` 的实际耗时（秒），从开始分配图块到所有工作线程结束。场景及贴图加载、BVH 构建、画布分配和 PPM 写盘都在这个计时区间之外。

## 场景设置

[forest.json](scene/forest.json) 是最小示例。它在原点放置一块石头，给它指定一份带颜色贴图的漫反射材质，再放置一盏点光源。下面是完整输入。

```json
{
  "camera": { "position": [0, 1, 4], "target": [0, 0.3, 0], "fov_degrees": 40 },
  "materials": { "stone": { "type": "diffuse", "texture": "../assets/rock.ppm" } },
  "objects": [
    { "mesh": "../assets/rock.obj", "position": [0, 0, 0], "material": "stone" }
  ],
  "lights": [
    { "type": "point", "position": [2, 3, 4], "intensity": [40, 40, 40] }
  ]
}
```

### JSON 字段层次

`camera`、`materials`、`objects` 和 `lights` 为必填字段，`film` 和 `medium` 可选。`materials` 按名称定义材质，`objects` 和 `lights` 是数组，每项分别放置一个模型或一盏灯。树中按 `type` 展开可选类型。写 JSON 时，所选类型的参数和 `type` 写在同一个对象里。网格和贴图的相对路径都从场景 JSON 所在目录起算。

```text
场景
├── film                            可选，场景默认画幅
│   ├── width                       可选，像素宽度，整数 1–16384，默认 256
│   └── height                      可选，像素高度，整数 1–16384，默认 256
├── medium                          可选，一块均匀雾区，省略时无雾
│   ├── min                         世界坐标 [x, y, z]，每个分量小于 max 的对应分量
│   ├── max                         雾区盒子另一角的世界坐标 [x, y, z]
│   ├── density                     非负消光系数（场景长度的倒数），取 0 关闭雾区
│   ├── albedo                      散射占消光的比例，范围 [0, 1]，0 为纯吸收，1 为纯散射
│   └── emission                    可选，每单位光学厚度的发光量，非负线性 RGB，默认 [0, 0, 0]
├── camera                          相机，位置与注视点均为世界坐标
│   ├── position                    相机位置 [x, y, z]
│   ├── target                      注视点 [x, y, z]
│   ├── fov_degrees                 垂直视场角，单位为度，0 < 值 < 179
│   ├── lens_radius                 可选，光圈半径 ≥ 0，默认 0（针孔）
│   ├── focus_distance              可选，沿相机前方到焦平面的距离 > 0，默认 4
│   ├── shutter_open                可选，快门开启时刻（秒），与 shutter_close 成对填写
│   └── shutter_close               快门关闭时刻 ≥ 开启时刻，两者省略时固定在 0 秒
├── materials                       材质名称 → 材质定义
│   └── <材质名>                     自定，例如 stone，可被多个物体引用
│       ├── type                    材质类型
│       │   ├── "diffuse"           color 或 texture 二选一
│       │   │   ├── color           常量反照率 [r, g, b]，各通道在 [0, 1] 内
│       │   │   ├── texture         颜色贴图路径（P3 PPM），按 UV 读取反照率
│       │   │   └── toon_bands      可选整数。0（默认）为连续明暗，2 或更大为明暗档数，包含最暗档和最亮档
│       │   ├── "mirror"            color 为镜面反射率 [r, g, b]，各通道在 [0, 1] 内
│       │   ├── "thin_glass"        一层几何面代表整片平行薄窗。ior 为玻璃相对周围介质的折射率，必填。
│       │   │                       默认无色，color 可调反射颜色。相机和阴影使用双界面 Fresnel，透射沿原方向。
│       │   ├── "glass"             理想玻璃
│       │   │   ├── ior             550 nm 绿光的折射率，必须大于 0
│       │   │   └── cauchy_b        可选，柯西色散系数（μm²）。默认 0 为普通玻璃，正值使蓝光折射率高于红光，三个通道的折射率都须为正
│       │   ├── "principled"        color 或 texture 二选一，作为底色
│       │   │   ├── metallic        可选，金属度 [0, 1]，默认 0
│       │   │   │                   金属部分采用 GGX 单次反射与 Kulla–Conty 多次散射能量补偿，coated 的金属基底也使用此模型。
│       │   │   ├── roughness       可选，常量粗糙度 [0, 1]，默认 0.5
│       │   │   ├── normal_map      可选，切线空间法线贴图（线性 P3 PPM，绿色正方向沿 +V）
│       │   │   ├── normal_map_enabled     布尔值，提供路径时默认 true，false 使用模型着色法线
│       │   │   ├── roughness_map   可选，线性 P3 PPM，以红通道覆盖该点的 roughness
│       │   │   └── roughness_map_enabled  布尔值，提供路径时默认 true，false 使用常量 roughness
│       │   └── "emissive"          color 为发射辐亮度 [r, g, b]，各通道 ≥ 0，可大于 1
│       ├── texture_filter          diffuse、principled 的底色贴图可选。nearest（默认）取最近纹素，bilinear 固定原图做双线性过滤，mipmap 按像素覆盖范围选层并做三线性过滤
│       ├── opacity                 非发光材质可选，表面覆盖率在 [0, 1] 内，默认 1
│       └── opacity_map             非发光材质可选，覆盖率贴图路径（P3 PPM）
├── objects[]                       每项放置一份 OBJ，同一网格可多次摆放
│   ├── mesh                        三角面 OBJ 路径
│   ├── position                    0 秒时相对模型原点施加的平移 [x, y, z]
│   ├── material                    引用 materials 中的名称，例如 "stone"
│   └── velocity                    可选，世界坐标中的平移速度，单位为场景长度/秒，默认 [0, 0, 0]
└── lights[]                        每项定义一盏灯
    └── type                        三选一
        ├── "point"                 点光源
        │   ├── position            光源位置 [x, y, z]
        │   └── intensity           RGB 辐射强度，各通道 ≥ 0
        ├── "area"                  单面发光的平行四边形
        │   ├── origin              发光面的一个角点 [x, y, z]
        │   ├── u                   从 origin 出发的第一条边向量
        │   ├── v                   从 origin 出发的第二条边向量，u × v 非零并指向发光侧
        │   └── radiance            正面发出的 RGB 辐亮度，各通道 ≥ 0
        └── "environment"           HDR 环境光，每个场景至多一个，可与点光和面光并用
            ├── map                 必填，经纬度 RGB 浮点 PFM 贴图，相对路径从场景 JSON 所在目录起算
            ├── rotation_degrees    可选，绕世界 Y 轴旋转的角度，默认 0°，正 90° 将 +X 转向 +Z
            └── intensity           可选，辐亮度的非负倍数，默认 1
```

### 材质类型与光学行为

1. **漫反射 `diffuse`**。`forest.json` 的石头使用 `{"type": "diffuse", "texture": "../assets/rock.ppm"}`。射线命中时，程序用该点的 UV 查出反照率，再按朗伯模型计算直接光，并在表面上方按余弦加权采样下一跳。纯色物体可以用 `color` 为整个表面给定同一个反照率。
2. **理想镜面 `mirror`**。潮汐观测站的海面使用 `{"type": "mirror", "color": [0.27, 0.61, 0.7]}`。命中点的法线决定唯一的反射方向，`color` 决定红、绿、蓝三个通道分别保留多少反射光。水面的起伏和法线来自 OBJ，镜面材质负责沿该方向继续追踪。
3. **理想玻璃 `glass`**。灯室玻璃使用 `{"type": "glass", "ior": 1.45}`。射线进入或离开玻璃时，程序根据入射角和界面两侧的折射率计算菲涅耳反射概率。每次命中按该概率选择反射或折射，折射方向遵循斯涅尔定律，发生全反射时只走反射方向。
4. **自发光 `emissive`**。灯芯使用 `{"type": "emissive", "color": [9, 3.1, 0.65]}`。这里的 `color` 给出表面自身发出的光。路径击中正面就累加发光贡献，击中背面则贡献为零，两种情况都在这里终止。若希望积分器从其他表面直接向一块发光面采样，可在 `lights[]` 中定义 `area` 灯。
5. **Principled BSDF `principled`**。例如 `{"type": "principled", "color": [0.8, 0.32, 0.12], "metallic": 0.7, "roughness": 0.35}`。金属度为 0 时，底色决定漫反射颜色，正视表面的镜面反射率为 4%。金属度为 1 时，只保留由底色着色的微表面反射。提高粗糙度会拓宽高光，使倒影更模糊。

材质名负责把配置和网格连起来。例如，`forest.json` 中的 `objects[0].material` 引用 `"stone"`，加载器便将这份漫反射材质绑定到 `rock.obj` 的每个三角形上。[石头场景](scene/forest.json) · [观测站材质配置](scene/tidewatch.json) · [材质参数解析](src/scene/material_reader.cpp) · [散射实现](src/cpu/materials/material.cpp) · [发光命中处理](src/cpu/path_integrator.cpp)

### 网格和贴图格式

OBJ 使用三角面。`v` 存顶点位置，`vt` 存二维纹理坐标，`vn` 存法线。`f` 的三个面角可用 `v`、`v/vt`、`v//vn` 或 `v/vt/vn` 分别引用这些数据。三个角都有法线时，程序在命中点插值着色法线，否则使用面法线。颜色贴图使用 P3 PPM，加载时从 sRGB 转为线性 RGB。覆盖率贴图同样使用 P3，红通道直接作为线性覆盖率。[岩石网格](assets/rock.obj) · [OBJ 读取](src/scene/assets.cpp) · [贴图读取](src/scene/texture.cpp)

## `main()` 的调用流程

执行 `path_tracer` 后，程序从 `apps/offline/main.cpp` 的 `main()` 开始。下面按执行顺序列出它直接调用的函数，以及每一步交给下一步的数据。[主入口](apps/offline/main.cpp)

```text
main(argc, argv)
├── parse_arguments(...)           → 场景路径和本次运行的覆盖参数
├── load_scene_file(path)          → World，包含相机、图元、材质和光源
├── RenderScene(std::move(world))  → 可供所有线程查询的场景，含 BVH
├── Film(width, height)            → 以最终宽高分配线性 RGB 像素数组
├── render(scene, film, settings)  → 填满 film.pixels，等待所有工作线程结束
└── film.write("path.ppm")         → 在当前工作目录写出 P3 PPM
```

### 1. 命令行参数与场景路径解析

`parse_arguments()` 逐对读取命令行选项。`main()` 将指定的 `spp` 和线程数应用到 `RenderSettings`，给单独的场景文件名补上 `scene/` 前缀。加载 JSON 后再逐轴确定画布尺寸，优先级为命令行、场景 `film`、默认尺寸。最大反弹深度 16、随机种子 1 和默认的直接光采样模式 NEE 均来自 `RenderSettings`。[参数解析](apps/offline/options.cpp) · [渲染设置](src/common/render_settings.h)

### 2. `World` 对象的构建

```text
load_scene_file(path)
├── Json::parse() → json_fields::expect_fields()   解析 JSON，检查顶层字段
├── film_dimension()                               若存在 film，校验并读取场景宽高
├── read_camera() → Camera::validate()             读取并校验视点、朝向、视场角
├── read_material()                                构造 stone 漫反射材质
│   └── read_texture() → Texture::load()           读取 rock.ppm，将颜色解码为线性 RGB
├── load_obj()                                     读取 rock.obj，绑定 stone 的材质编号
│   └── Transform::point()                         将模型中的顶点变换到世界坐标
└── add_light()                                    将这盏点光源登记到 world.lights.points
```

加载器先为 `stone` 分配编号 0，把材质存入 `world.materials[0]`。随后处理 JSON 的 `objects[0]`，按名字查到编号 0，把它连同 OBJ 路径和位置交给 `load_obj()`。所以一条 JSON 摆放记录导入后，对应 `world.scene.objects` 中的八个三角形，每个三角形都带有材质编号和各面角的 UV。点光源只登记位置和强度。如果场景换用面光源，`add_light()` 会调用 `World::add_area()`，再登记发光材质和两个可以被射线击中的灯面三角形。[场景装配](src/scene/scene_loader.cpp) · [材质读取](src/scene/material_reader.cpp) · [OBJ 导入](src/scene/assets.cpp) · [面光源登记](src/scene/world.cpp)

### 3. BVH 构建与 `Film` 初始化

`RenderScene` 的构造函数接管 `World`，按相机快门区间调用一次 `BVH::build()`。`bounds()` 先计算每个三角形在该区间内的包围盒，局部函数 `build_range` 合并当前组的包围盒，默认按 SAH 选择分割位置，显式选择 `median` 时沿最长轴按盒中心排序并从中间分组，递归到每个叶节点只存一个图元索引。稍后每条射线查询的都是这棵树。[RenderScene 构造](src/scene/world.cpp) · [BVH 建树与遍历](src/accel/bvh_sah.cpp)

接下来 `main()` 按已解析的宽高创建 `Film`。例如 `forest.json` 省略了 `film`，按默认参数运行时画布为 256 × 256，共 65,536 个像素。工作线程共享只读的 `RenderScene`，将各自负责的像素写入同一个 `Film`。[场景查询接口](src/scene/world.h) · [Film 定义](src/film/film.h)

### 4. 工作线程的图块分配与像素采样

`cpu/render.cpp` 实现整帧入口 `render()`。它分配图块、发起相机采样，并对每条射线调用 `integrate()`。积分器通过 `RenderScene::intersect()` 查找最近命中，直接光计算通过 `RenderScene::visibility()` 查询到光源的透过率。这两个查询都实现在 `scene/world.cpp`。[整帧调度](src/cpu/render.cpp) · [路径积分](src/cpu/path_integrator.cpp) · [场景查询](src/cpu/surface.cpp)

```text
render(scene, film, settings)
├── 启动 settings.threads 个线程，执行局部函数 worker
│   ├── next.fetch_add(1) 领取一个 16 × 16 图块，逐行遍历其中的像素
│   └── 对每个像素 (x, y)
│       ├── 循环 settings.spp 次，每次都依次完成下面三步
│       │   ├── Sampler::next() 两次，在像素内随机取样得到 (u, v)
│       │   ├── Camera::sample(u, v, ...) → Camera::generate() → Ray
│       │   └── integrate(scene, ray, ...) → 将这一条路径的线性 RGB 加进 sum
│       └── film.pixels[y * width + x] = sum / settings.spp
└── join() 等待所有工作线程结束，返回 main()
```

`Camera::generate()` 用相机朝向、垂直视场角和画幅宽高比，把画面坐标 `(u, v)` 换成世界空间中的射线方向。`forest.json` 使用针孔和固定快门，每条相机射线从 `[0, 1, 4]` 出发，时刻为 0。其他场景如果设置了光圈或快门区间，`Camera::sample()` 还会采样镜头位置或射线时刻。每份样本的随机序列由种子、像素编号和样本编号决定，因此改变线程数只会改变由哪个线程领取图块。[线程与像素循环](src/cpu/render.cpp) · [相机射线](src/cpu/camera.cpp)

### 5. 单条光路的积分

以下展开一次命中岩石、点光源位于受光侧的反弹。`integrate()` 用循环追踪同一条路径，维护两个 RGB 值。`result` 累加已经收到的光，`throughput` 记录沿途各次散射相乘的权重。[路径积分循环](src/cpu/path_integrator.cpp)

```text
integrate(scene, ray, ...)
├── scene.intersect() → BVH::intersect()
│   ├── AABB::intersect()                  淘汰射线碰不到的包围盒
│   └── Triangle::intersect()              在候选叶节点求交，最近命中写入 HitRecord
├── scene.material(hit) → material.alpha() 用材质编号找到 stone，检查表面覆盖率
├── direct_lighting()                      估计石头上这个点收到的直接光
│   └── Lighting::sample_each()
│       ├── Lighting::sample(point, ...)    算出朝向灯的方向、距离和按距离平方衰减的光照
│       └── 对这份光源样本执行回调
│           ├── evaluate_bsdf()            计算石头沿这个方向的漫反射
│           │   └── albedo() → Texture::value(hit.uv)
│           └── scene.visibility()         用阴影射线检查命中点到灯之间的遮挡
│               ├── spawn()                从表面稍微偏移的位置发射阴影射线
│               └── shadow_transmittance() → scene.intersect()，逐层累乘透过率
├── sample_bsdf()                          按材质抽取下一跳的方向和权重
└── spawn(hit, sampled.direction)          生成下一跳射线，回到循环顶部求交
```

#### 射线求交与命中记录

`Triangle::intersect()` 用命中点的重心坐标插值 UV。最终留下的 `HitRecord` 包含最近命中的位置、法线、UV 和材质编号。若整条射线都未命中，积分器改调 `Lighting::escape()` 查询背景，计入贡献后结束这条路径。命中自发光面时则检查正反面，计入正面的发光贡献后结束。[图元求交](src/core/geometry.cpp) · [命中记录](src/core/ray.h) · [背景查询](src/cpu/lighting/lights.cpp)

#### 直接光照与可见性查询

相机射线确定石头表面的可见点。计算该点接收的直接光时，还需检查它与光源之间的遮挡。`evaluate_bsdf()` 用命中点的贴图反照率求出漫反射系数，`visibility()` 则向点光源发出阴影射线，只检查命中点到灯之间的线段，遇到遮挡层就将透过率乘以 `1 − α`。`direct_lighting()` 根据材质、入射光、入射角和可见性返回直接光贡献，积分器以 `result += throughput × direct` 逐通道累加。[直接光计算](src/cpu/direct_lighting.cpp) · [逐灯采样](src/cpu/lighting/lights.h) · [阴影查询](src/cpu/surface.cpp)

#### 散射采样与路径终止

对石头的漫反射材质，`sample_bsdf()` 按余弦加权分布抽取漫反射方向，返回的权重是该 UV 处的反照率。积分器将权重乘入 `throughput`，用 `spawn()` 生成保持原采样时刻的新射线。从第四次散射起，俄罗斯轮盘赌按路径权重决定是否继续，存活路径除以存活概率作补偿。路径结束时，`integrate()` 把 `result` 返回给第 4 步的样本循环。[材质散射](src/cpu/materials/material.cpp) · [路径积分](src/cpu/path_integrator.cpp)

### 6. 颜色编码与 PPM 输出

所有像素算完后，控制回到 `main()`，它调用 `film.write("path.ppm")`。对每个颜色通道，`Film::write()` 先应用曝光，将非负值 `x` 按 `x / (1 + x)` 压缩到显示范围，再作 sRGB 编码、量化成 0–255 的整数，依次写入 P3 文件。显示变换作用于已经平均好的像素。[写出实现](src/film/film.cpp)

场景 JSON 可配置点光、面光和 HDR 环境光。使用 `--mode mis` 可对面光源和 HDR 环境光启用多重重要性采样。[直接光估计](src/cpu/direct_lighting.cpp)

## 场景示例

沿用上面的命令，将 `forest.json` 换成同目录的文件即可。也可以复制一个示例，修改相机、材质或物体摆放，再交给同一程序读取。

| 场景 | 配置要点 |
| --- | --- |
| [depth_of_field.json](scene/depth_of_field.json) | 同一个岩石网格分别摆在近处和远处。用 `focus_distance` 指定焦平面，用 `lens_radius` 调整光圈半径，设为 0 即恢复针孔相机。 |
| [alpha_shadow.json](scene/alpha_shadow.json) | 一张薄片通过 `opacity_map` 定义叶片覆盖率。阴影射线每穿过一层，就将透过的直接光乘以该处的 `1 − α`。 |
| [volume_alpha_shadow.json](scene/volume_alpha_shadow.json) | 点光源照向雾层下方的地面。默认雾层从 `y = 2` 到 `y = 4`，将 `medium.max` 的 Y 分量改为 `6` 即可加厚到 4 个单位。将 `density` 设为 `0` 可查看无雾基准。 |
| [height_fog.json](scene/height_fog.json) | 不同高度的同色球体用于观察底浓顶淡的雾。调整 `density` 与 `density_top`，两者相等时退化为均匀雾。 |
| [motion_blur.json](scene/motion_blur.json) | 相机固定，快门从 0 秒开到 1 秒。石头的 `velocity` 是 `[1.6, 0, 0]`，在射线时刻 `t` 按 `position + velocity × t` 定位。 |
| [hdr_environment.json](scene/hdr_environment.json) | 左侧灰色漫反射球和右侧镜面球共用一个球体网格。将 `rotation_degrees` 从 0 改为 90，可观察受光方向和镜面倒影的移动。 |
| [mis_sampling.json](scene/mis_sampling.json) | 小面光源与 HDR 天空共同照亮两颗球。固定 `--spp` 并切换 `--mode`，可观察三种策略的噪声差异。 |
| [principled_maps.json](scene/principled_maps.json) | 面光源斜照一块平板。分别切换 `normal_map_enabled` 和 `roughness_map_enabled`，观察细条纹引起的高光偏转和两个宽分区的高光宽度。 |
| [mipmap_pier.json](scene/mipmap_pier.json) | 沿斜向延伸的栈桥看近、远两端的木纹。将 `boards.texture_filter` 在 `bilinear` 和 `mipmap` 间切换，可在同一机位比较固定原图与自适应选层。 |
| [toon_shading.json](scene/toon_shading.json) | 点光源从左上方照亮橙色球体。将 `sphere.toon_bands` 从 4 改为 0，可对照同一球面的四档明暗与连续渐变。 |
| [prism_dispersion.json](scene/prism_dispersion.json) | 透过 30° 玻璃棱镜观察白色狭缝。将 `prism.cauchy_b` 从 0 改为 0.04，可观察狭缝像分成三条色带。示例放大了色散系数，便于看清间距。 |
| [coated_material.json](scene/coated_material.json) | 从左到右为裸基底、透明清漆和有色吸收清漆。调整涂层粗糙度与厚度，观察高光及下层衰减。 |
| [tidewatch.json](scene/tidewatch.json) | 潮汐观测站将塔楼、码头、海面和帆船组合在一份 JSON 中。海面用带法线的波浪网格配合镜面材质，船的多个部件共用平移速度。 |

## 项目结构（Q9）

```text
apps/
├── offline/             JSON 离线渲染入口与原有法线预览程序
├── viewer/              预留交互窗口和推流入口（M2、M5）
└── bench/main.cpp       现有 bvh_compare 的命令行入口
src/
├── core/                向量、射线、采样、求交数学与基础几何
├── scene/               scene_desc.h、scene_loader.*、assets.*、world.*
├── accel/               bvh_sah.* 建树；traversal.* 最近命中与透明阴影
│                        bvh_gpu_build.cu 和 bvh_wide.h 预留给 M1
├── cpu/                 FP64 积分、直接光、介质、相机、像素循环
│   ├── materials/
│   ├── textures/
│   └── lighting/
├── gpu/                 renderer.*、device_scene.*、path_state.cuh、profiler.cuh
│   ├── kernels/         generate、intersect、shade、shadow、accumulate
│   └── shading/         FP32 BSDF、介质和光照
├── realtime/            预留帧预算、G-buffer、SVGF 与 ReSTIR DI
├── film/                线性 RGB 与 PPM/PFM 写出
└── common/              两端共用的设置、平台声明和云密度函数
web/                     预留浏览器显示与输入回传（M5）
scene/、assets/          正式 JSON 与网格、纹理等输入
tests/
├── unit/                CPU、场景加载和离线 CLI 回归
├── parity/              CPU/GPU、BVH、采样对照与 C1/C2 主机侧参考
└── scenes/              测试场景与固定输入
bench/                   基准运行说明；后续配置、结果和绘图脚本
docs/                    架构阅读指南、素材来源与阶段记录（旧版说明在 history/）
```

`World` 持有场景数据，`RenderScene::description()` 提供按值返回的只读 POD 视图。CPU 与 GPU 共用场景参数、相机和已建好的 BVH。CPU 在主机上逐样本积分，GPU 上传时将共享数据打包成 FP32，再由自己的内核渲染。一次上传可以连续调用多次 `render_frame`，每次传入相机和采样数，每次得到一张完整图。构建选项为 `ACG_CUDA`、`BUILD_TESTING` 和为 M2 预留的 `ACG_VIEWER`。可运行的基准沿用 `bvh_compare` 命令。[场景视图](src/scene/scene_desc.h) · [阅读指南](docs/RENDERER_GUIDE.md) · [基准](bench/README.md)

三套重建场景位于 `scene/reconstructions/`，各自附有模型、贴图和运行说明。构建示例统一写入仓库外的 `../tmp/acg-build/`。本机旧渲染在 `../tmp/acg-project-local/renders/`，历次构建中保留的场景和结果在 `../tmp/acg-project-local/history/legacy-builds/`。

### A1：SAH 加速结构

命令行默认采用 `--bvh sah` 的表面积启发式建树，`--bvh median` 选择中位数划分。SAH 按图元在快门区间内的包围盒中心，分别沿 X、Y、Z 轴分成 12 个桶。建树时累计每个候选切分点两侧的包围盒和图元数，选取“左盒表面积 × 左侧图元数 + 右盒表面积 × 右侧图元数”最小的切分点，再递归到每个叶子只含一个图元。没有有效切分点时回退到中位数划分。两种策略共用同一套最近命中遍历。

### A2：HDR 环境光

场景加载器读取 `lights[]` 中的浮点 PFM 环境贴图，按每个像素的亮度与立体角之积建立采样分布。漫反射表面从环境采样入射光，并检查该方向的遮挡。相机射线或镜面反射射线离开场景时，沿射线方向查询同一张贴图，使照明和倒影遵循相同的旋转角与强度。

### A3：多重重要性采样 MIS

`--mode mis` 结合光源采样与 BSDF 采样。两种策略都能采到同一面光源或环境方向时，当前策略按 `p² / (p² + q²)` 加权，`p` 和 `q` 分别是当前策略和另一策略在该方向上的立体角概率密度。积分器记录上一跳的 BSDF 密度，以便在射线命中光源或逃逸到环境时计算互补权重。点光源的直接采样和理想镜面、玻璃散射后的光源命中取权重 1。

### A4：均匀介质体渲染

`tidewatch.json` 在灯塔周围定义了一块均匀雾区。积分器在射线进入雾区后按密度采样自由程，发生碰撞时按 `albedo` 加权，向各方向等概率散射。直接采光时，阴影射线按雾内传播距离 `d` 计入透射率 `exp(−density × d)`。

### A5：体积自发光

例如在灯塔雾区的 `medium` 中加入 `"emission": [0.8, 0.25, 0.05]`，即可让雾发出暖橙色的光。积分器取射线到最近表面或离开雾区前的雾内长度 `d`，将 `emission × (1 − exp(−density × d))` 乘以当前路径权重，累加到像素的线性 RGB。

### A6：体积 Alpha 阴影

从地面的受光点向点光源发出阴影射线，按射线在雾内的实际长度 `d` 计算透射率 `T = exp(−density × d)`。体积 Alpha 为 `1 − T`，地面接收的直接光乘以 `T`，因此同一位置的雾层越厚，阴影越深。

### A7：非均匀介质

`medium` 增加 `type: "height_linear"`，以原 `density` 为盒底消光系数、必填的 `density_top` 为盒顶消光系数，两者均非负，沿高度线性插值。沿射线解析积分光学厚度 `τ`，以 `exp(−τ)` 计算透过率，并反解光学厚度采样散射位置。相机、阴影和体积发光共用该模型。省略 `type` 时保持原均匀雾。

### B1：Principled BSDF

`metallic` 在带漫反射的非金属与有色金属反射之间插值。GGX 微表面反射使用 Schlick 菲涅耳和 Smith 遮蔽项，分布参数取 `max(roughness², 0.001)`。采样时在余弦加权的漫反射方向与 GGX 反射方向之间选择，用完整 BSDF 和混合 PDF 计算路径权重，并将同一 PDF 用于 MIS。

### B2：法线贴图、粗糙度属性贴图

两张贴图都按命中点的 UV 读取线性数据。法线贴图的 RGB 解码为切线空间方向，再按 UV 的朝向转换为着色法线，供直接光和反射采样共用。粗糙度贴图的红通道给出局部粗糙度，参与 GGX 求值与采样。两张图分别通过各自的 `_enabled` 字段开关。

### B3：自适应 mipmap

加载底色贴图时，`mipmap` 在线性 RGB 中按面积平均，依次生成并保存缩小的纹理，直到 1×1。渲染时根据视场角、输出高度和传播距离估计像素的射线锥宽度，再通过表面几何和 UV 梯度求得覆盖范围的长轴。若长轴覆盖 `ρ` 个纹素，取 `log₂(max(1, ρ))` 选择层级，在相邻两层分别做双线性采样后插值。

### B4：卡通风格渲染

漫反射材质将着色法线与光照方向的夹角余弦舍入到最近的亮度档位。四档对应 0、1/3、2/3 和 1。直接光求值和散射采样共用这一响应，光源衰减与阴影透射率仍按场景计算。

### B5：色散

用 650、550、450 nm 分别代表红、绿、蓝光，以 `n(λ) = ior + cauchy_b × (1/λ² − 1/0.55²)` 计算折射率，公式中的 λ 以 μm 计。启用色散时，每个相机样本沿三个波长分别追踪，同一波长在棱镜的入射面和出射面使用同一折射率。蓝光折射率较高，经过两个不平行的棱面后比红光偏折更多，因此同一条白色狭缝在画面上形成位置不同的色带。

### B6：多层材质

`coated` 在 Principled 基底上增加介电 GGX 清漆层。`coat_ior` 和 `coat_roughness` 控制上层反射，`coat_thickness`（场景长度）与 `coat_absorption`（长度倒数）控制下层光经双程透射后的 RGB 吸收。采样使用两层的混合 PDF，兼容 MIS；`coat_weight: 0` 恢复原材质。当前为单次散射近似，不含层内多次反射和完整折射方向变换。

## GPU render

CPU 后端使用 FP64。当前 `--backend=gpu` 使用 C3：CPU 加载场景、建立 SAH BVH 并写 PPM，GPU 使用 FP32 生成相机样本、推进路径、着色、求阴影透射率并累加线性 RGB。随机数状态使用 64 位整数。

### C1：单独针对 BVH intersection 的 kernel

CPU 建立覆盖快门区间的 SAH BVH。CUDA 后端将场景转换为局部坐标，每个线程为一条射线顺序遍历 DFS 节点，包围盒未命中时跳过整棵子树。叶子测试三角形或球，返回最近命中的图元编号、距离和重心坐标。CPU 根据这些参数还原命中并处理材质、MIS、介质、色散和轮盘赌。[CUDA 求交](src/accel/traversal.cuh) · [路径积分](src/cpu/path_integrator.cpp)

主路径队列最多容纳 32,768 条路径，每个 block 有 256 个线程。初始射线按 16 × 16 图块、样本编号和图块内的像素行排列。返回命中后，CPU 整理继续反弹及穿过透明表面的主路径，将待续查的阴影和就绪主射线分别紧凑排列，再合并为一次求交调用。半透明遮挡逐次推进交点下界并累乘透射率，只有所属的路径等待该阴影；其他路径可以继续反弹或结束。同一样本保留自己的随机数状态；像素按样本编号累加。[批次调度](tests/parity/host_wavefront.cpp)

`--gpu-refill-threshold N` 控制何时补充相机路径，只对 `--backend=gpu` 生效。范围为 0 到 32,768。默认值 **8,192** 取容量的四分之一，参考 Cycles 的活跃主路径比例。正在等待自身直接光贡献的路径也占一个活动槽。每轮开始时，如果队列已空或活动槽数严格低于 N，就从剩余相机样本补到容量。N 为 0 时，当前组跑空才取下一组。最后只剩少量射线时按实际数量发射。为控制有序成像的内存占用，每处理至多 262,144 个相机样本就归并一次颜色。[Cycles 调度源码](https://github.com/blender/blender/blob/main/intern/cycles/integrator/path_trace_work_gpu.cpp)

在具有 CUDA 12.8 工具链、CMake 3.18 以上和 OpenMP 的 Linux RTX 5090 机器上，可用以下命令复现 CPU/GPU 同配置对照。两次运行使用各自的空输出目录。CPU 构建沿用文首命令，默认后端为 CPU。

```sh
cmake -S . -B ../tmp/acg-build/cuda -DCMAKE_BUILD_TYPE=Release -DACG_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120
cmake --build ../tmp/acg-build/cuda --parallel
ctest --test-dir ../tmp/acg-build/cuda --output-on-failure
scene_file="$PWD/scene/tidewatch.json"
mkdir -p ../tmp/acg-build/cuda/compare/cpu ../tmp/acg-build/cuda/compare/gpu
(cd ../tmp/acg-build/cuda/compare/cpu && ../../path_tracer --scene "$scene_file" --backend=cpu --width 160 --height 90 --spp 32 --threads 8 --mode mis)
(cd ../tmp/acg-build/cuda/compare/gpu && ../../path_tracer --scene "$scene_file" --backend=gpu --width 160 --height 90 --spp 32 --threads 8 --mode mis)
```

C2 版本的 GPU 日志记录准备显存的 `gpu_prepare_seconds` 和完整渲染的 `render_seconds`。`kernel_ms` 累计各批 CUDA 工作区间，C2 包含主射线求交和阴影可见性查询。`batch_ms` 还包含打包、传输和回收结果。这两项均包含在渲染区间中。`queries` 统计主机提交的射线条目，`batches` 统计提交批次。

#### FP64 转 FP32 时遇到的一个小问题

在高山湖场景里，射线穿过半透明针叶后要继续向前查找。如果只往前挪一点，这点偏移在 FP32 下可能被舍掉，下一次又会命中同一片针叶。现在沿用同一条射线，把下一次查询的距离下界推进到比上次命中距离至少大一个 FP32 刻度的位置，就能越过刚才那一层。

### C2：整条阴影射线的可见性查询

CPU 将起点、方向、快门时间和到光源的距离区间一次交给 GPU。一个 CUDA 线程负责一条阴影段，一次遍历最多收集最近的 8 层，按距离累乘 `T *= 1 - alpha`。遇到完全遮挡就返回 0，穿过 8 层后仍有剩余区间则继续遍历。CPU 每段只接收一个 FP32 表面透射率，再乘上介质透射率并累加该光源的贡献。在 C2 版本中，`--backend=gpu` 走这条混合路径，沿用 C1 的补队列阈值。当前 CLI 走下文的 C3 路径。[阴影遍历](src/accel/traversal.cu) · [不透明度采样](src/accel/traversal.cuh)

在 RTX 5090 上回放高山湖的 76,319 条阴影段，与 C1 相比，最大表面透射率差约为 8.96 × 10⁻⁸。固定阈值 24,576，增强版（384 × 256、32 spp、SAH、MIS、8 个 CPU 线程）三次运行的渲染中位数从 34.64 秒降至 28.97 秒，启动到出图从 51.66 秒降至 45.74 秒。两版输出的 8 位 RGB 图逐像素一致。

### C3：路径状态常驻显存的 wavefront 渲染

每次最多追踪 32,768 个样本路径，沿用 16 × 16 图块取样顺序和 `--gpu-refill-threshold`。GPU 根据主射线的最近命中处理雾、表面和天空，再依次生成各光源的阴影段。每组最多处理四个光源，每个线程为一条路径按光源顺序结算贡献。轮盘赌和透明穿过也在 GPU 上执行。色散使用同一相机样本和初始随机序列追踪三个波段。每条路径持有自己的随机数状态，完成的样本按固定顺序累加。[设备场景](src/gpu/device_scene.cu) · [渲染循环](src/gpu/renderer.cu)

CPU 每轮读回三个 32 位队列统计值，最后一次下载线性 RGB，再由原有 Film 完成色调映射和写盘。`render_seconds` 包含队列分配及最终图像读回；`gpu_prepare_seconds` 记录静态场景上传。`main_queries` 是实际主射线数，`shadow_slots` 包含本批按光源预留的空槽。单独在 Linux 命令前设置 `ACG_CUDA_PROFILE=1` 可输出各 CUDA 阶段的累计毫秒数。正式速度对照使用未开启阶段计时的进程。

在同一台 RTX 5090 上用 SAH、MIS、32 spp 和阈值 24,576 各交替跑三次。高山湖增强版（384 × 256）的渲染中位数从 C2 的 28.66 秒降到 8.39 秒，启动到出图从 46.09 秒降到 25.60 秒。与 C2 的 8 位图比较，PSNR 为 49.20 dB；与同种子的 CPU FP64 图比较为 56.04 dB。三个种子下，C3 的平均线性 RGB 均比 C2 高约 0.15%。

## 待办

- [ ] 检查部分场景渲染结果整体偏暗的原因，重点核对光照计算、曝光和色调映射。
