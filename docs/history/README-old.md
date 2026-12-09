```powershell
cmake -S . -B build -G "MinGW Makefiles" -DCMAKE_CXX_COMPILER=g++ -DCMAKE_BUILD_TYPE=Release
cmake --build build --target path_tracer --parallel
.\build\path_tracer.exe --scene forest.json
```

在项目根目录（含 `CMakeLists.txt`）用 Windows PowerShell 运行，需已安装 CMake 和 MinGW-w64。前两行配置工程并生成 EXE。第三行导入场景、建立 BVH、计算像素，最后在**当前工作目录**写出 `path.ppm`。写入器会保留已有的同名文件。重复运行前，可以先给上一张图改名。

```text
Loaded scene/forest.json (primitives=8, materials=1)
Prepared RenderScene and Film (256x256)
Rendered 65536 pixels (64 samples/pixel, threads=1)
Wrote path.ppm
```

| 命令行参数 | 含义 |
| --- | --- |
| `--scene <文件>`（必填） | 场景 JSON。单独的文件名从当前目录的 `scene/` 下查找。带目录的路径按给定路径打开。例如 `--scene forest.json` 与 `--scene scene/forest.json` 在项目根目录指向同一文件。 |
| `--threads <整数>`（可选） | CPU 渲染工作线程数，范围 1–256，默认 1。例如 `.\build\path_tracer.exe --scene forest.json --threads 4` 用四个工作线程分摊图块，每像素仍采样 64 次。 |

### 场景设置

场景使用 UTF-8 JSON，便于直接阅读、手写和比较两次编辑。JSON 描述物体的摆放和引用关系，网格的顶点与面保存在 OBJ 中。加载器将它们装配成内存中的 `World`。以后接入其他场景格式时，可将相机、材质、物体和灯光映射到同一个 `World`。

下面是 `scene/forest.json` 的完整内容。这个测试场景只放一块森林岩石，便于核对读入的八个三角形。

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

#### 字段结构

四个顶层字段均必填。每份材质、每盏灯各选一种 `type`。下表标出可选字段和默认值。坐标、边向量和 RGB 都用三个数表示。

```text
场景
├── camera                         固定机位，默认针孔相机
│   ├── position                   世界坐标中的相机位置
│   ├── target                     注视点的世界坐标
│   ├── fov_degrees                垂直视场角，单位为度，0 < 值 < 179
│   ├── lens_radius                可选，光圈半径 ≥ 0，默认 0，单位与场景长度一致
│   ├── focus_distance             可选，沿相机前方到焦平面的距离 > 0，默认 4
│   ├── shutter_open               可选，开始曝光的时刻（秒），与 shutter_close 成对指定
│   └── shutter_close              结束曝光的时刻 ≥ shutter_open。两项都省略时固定在 0 秒
├── materials                      名称 → 材质定义，可供多个物体引用
│   └── <材质名>                    例如 stone
│       ├── opacity                可选，非发光材质的覆盖率 [0,1]，默认 1
│       ├── opacity_map            可选，覆盖率贴图的 P3 PPM 路径，相对于本 JSON 所在目录
│       └── type                   枚举，四选一，各分支参数与 type 同级
│           ├── diffuse            漫反射，反射率来源二选一
│           │   ├── color          常量线性 RGB [r,g,b]，各通道 ∈ [0,1]
│           │   └── texture        颜色贴图的 P3 PPM 路径，相对于本 JSON 所在目录
│           ├── mirror             理想镜面  color [r,g,b]，各通道反射率 ∈ [0,1]
│           ├── glass              理想玻璃  ior，正数，介质折射率
│           └── emissive           自发光    color [r,g,b]，各通道发射辐亮度 ≥ 0
├── objects[]                      每项放置一个模型
│   ├── mesh                       三角面 OBJ 文件，相对路径从本 JSON 所在目录解析
│   ├── position                   在 0 秒时的世界坐标平移量 [x,y,z]
│   ├── velocity                   可选，整个 OBJ 的匀速平移速度，世界坐标单位/秒，默认 [0,0,0]
│   └── material                   materials 中已有的名称，例如 "stone"
└── lights[]                       每项定义一盏灯
    └── type                       枚举，二选一，各分支参数与 type 同级
        ├── point                  点光源
        │   ├── position           光源的世界坐标
        │   └── intensity          线性 RGB 辐射强度，各通道 ≥ 0
        └── area                   单面平行四边形面光源
            ├── origin             发光面的一个角点
            ├── u                  从 origin 出发的第一条边向量
            ├── v                  从 origin 出发的第二条边向量，与 u 张成非零面积
            └── radiance           正面发射的线性 RGB 辐亮度，各通道 ≥ 0
```

例如，在 `lights` 数组里加入下面一项，就会在 `y = 3` 处放置一块 2 × 2 的发光面。`u` 和 `v` 各是一条三维边向量。面上一点可写成 `origin + s·u + t·v`，其中 `s, t ∈ [0,1]`。`u × v = [0,-4,0]`，所以正面朝下。正面半球内的方向都能收到它的光，包括斜向。

```json
{ "type": "area", "origin": [-1, 3, -1], "u": [2, 0, 0], "v": [0, 0, 2], "radiance": [5, 5, 5] }
```

#### 用同一条渲染命令观察三种效果

把 `--scene forest.json` 中的文件名换成下表中的任意一个即可。三个示例复用引擎的默认采样设置。

| 场景 | 看哪里 | 怎样做对照 |
| --- | --- | --- |
| [depth_of_field.json](../../scene/depth_of_field.json) | 相机对焦于近处石头，远处石头的轮廓变软。 | 将 `camera.lens_radius` 从 0.35 改为 0，用针孔从相同位置再拍一次。 |
| [alpha_shadow.json](../../scene/alpha_shadow.json) | 叶片是一张带 UV 的薄片，地面上的阴影跟随贴图形状。 | 去掉叶片材质的 `opacity_map` 可见整张方片的影子，再加 `"opacity": 0.5` 可见较浅的方形影子。 |
| [motion_blur.json](../../scene/motion_blur.json) | 机位固定，石头在一秒内从 x = −0.8 移动到 x = 0.8。 | 把两个快门时刻都设为 0、0.5 或 1，就能分别拍到起点、中点和终点。 |

**快门决定何时看，速度决定物体在哪里。** `Camera::sample()` 为一个像素的每个样本在快门区间内抽一个时刻，存入 `ray.time`。求交时，三角形的三个顶点都相对初始位置平移 `velocity × ray.time`。同一条路径的反射、折射和阴影射线沿用这个时刻。石头只在部分曝光时间遮住某些像素，取平均后，那些位置会同时显出石头和背景。下图前三格是瞬时快门，最后一格用同一台相机从 0 秒曝光到 1 秒。

![同一块石头在 0、0.5 和 1 秒的瞬时位置，以及整秒曝光得到的运动模糊](../../docs/images/rock-shutter.png)

**光圈决定从镜头的哪个位置看。** 半径为 0 时，每条相机射线都从针孔出发。半径大于 0 时，同一画面采样位置的射线可以从光圈圆盘上的不同位置出发，并朝焦平面上的同一点会聚。离开焦平面后，这些射线落在不同位置，静止的物体也会产生离焦模糊。

**Alpha 表示薄片的覆盖率。** 有贴图时，实际覆盖率 α 等于 `opacity` 乘以该 UV 处的贴图值。加载器将 P3 图像的红通道按线性数据读取，灰度图的三个通道相同。阴影射线遇到每张薄片时乘以 `1 − α`，因此两层 50% 覆盖的薄片让 25% 的直接光透过。颜色贴图仍按 sRGB 解码。

#### 综合场景 · 潮汐观测站

岛上主塔的灯芯装在八边形玻璃灯室里。沿外墙往下看，叶片遮罩贴在石墙前，木纹码头伸入海面，帆船、塔楼和远山映在有波纹的镜面上。矩形面光源照亮向阳一侧，点光源为背光面补光。远处的天空和太阳盘用发光面搭成。相机固定，对焦于岛上的建筑。[场景 JSON](../../scene/tidewatch.json) · [所用 OBJ 和来源](../../docs/ASSET_SOURCES.md)

![潮汐观测站实渲图，海岛灯塔、木栈桥与航行中的帆船](../../docs/images/tidewatch.png)

场景有 104 条摆放记录、33 个不同的 OBJ 和 16 份显式材质。加载后有 28,914 个三角形，其中两个属于面光源。在项目根目录运行 `.\build\path_tracer.exe --scene tidewatch.json --threads 8` 即可按默认 256×256、每像素 64 个样本出图。上图用相同的 JSON 和渲染库，指定 `Film(640, 640)`、`settings.spp = 128` 后将 PPM 无损转成 PNG。可用 `python tools/generate_tidewatch.py` 离线重新生成场景与程序化网格。

**船往哪里走？** 快门从 0 秒开到 0.45 秒。船体、桅杆、两面帆和尾流使用同一个世界坐标速度 `[0.09, 0, 0.48]`，因此整船沿 +Z 航行并略偏 +X，曝光中的位移为 `[0.0405, 0, 0.216]`。要让船从 A 在指定时间内驶到 B，可设 `velocity = (B − A) / 时长`。引擎按这条直线查询每个时刻的几何位置。当前没有物体间的碰撞响应，若航线穿过码头，渲染时两者就会相交。

### main 的运行流程

运行 `path_tracer --scene forest.json` 后，下面六步在同一个进程中完成。入口在 `src/main.cpp`。缩进表示工作发生在哪个函数内部。

```text
main()
├── 1  解析 --scene 和可选 --threads   得到场景文件路径和渲染工作线程数
├── 2  load_scene_file(path)          JSON、OBJ、贴图 → World（相机、几何、材质、光源）
├── 3  RenderScene(std::move(world))  接管 World，默认调用 BVH::build() 建立求交索引
├──    Film(256, 256)                 创建空白像素数组
├──    render(scene, film, settings)  工作线程按图块遍历像素
│   ├── 4  Camera::sample()           把本次随机选取的像素内位置转换为一条相机射线
│   ├── 5  integrate()                每生成一条射线就追踪一次，返回一份线性 RGB
│   └── 6  写入 film.pixels           每个像素的 64 份 RGB 取平均
└──    film.write("path.ppm")         render() 返回后，main 把整幅图保存到当前工作目录
```

第 4、5 步对同一像素交替执行 64 次。第 6 步的像素平均发生在 `render()` 内，写文件发生在 `main()` 内。另一个可执行文件 `normal_preview` 有自己的入口 `src/test/normal_main.cpp`，它用内置场景检查求交结果，把射线首次命中处的外法线方向显示为颜色。

### 解析命令

`src/main.cpp` 的 `parse_arguments()` 读取必填的 `--scene` 和可选的 `--threads`。`main()` 给单独的文件名补上 `scene/` 目录，把路径交给 `load_scene_file(path)`。线程数存入 `RenderSettings::threads`，等调用 `render(scene, film, settings)` 时生效。

### 导入场景

以 `--scene forest.json` 为例。每缩进一层，表示上一层函数调用了下一层函数。

```text
main()                        传入上一步得到的 scene/forest.json
└── load_scene_file()         打开 JSON，装配并返回 World
    ├── read_camera()         读取相机位置、注视点和垂直视场角
    ├── read_material()       读到 stone 的 diffuse 和 texture，按 JSON 所在目录拼出贴图路径
    │   └── Texture::load()   打开 rock.ppm，把像素解码为线性 RGB，存入内存
    ├── load_obj()            读取 rock.obj，平移顶点，把 8 个带材质编号的三角形加入场景
    └── add_light()           读取点光源的位置和强度，加入 world.lights.points
```

`load_scene_file()` 把 `read_material()` 返回的材质存入 `world.materials[0]`，并记录名称 `stone` 对应下标 `0`。随后它遍历 `objects`，按物体引用的名称查到这个编号，把它连同 OBJ 路径和位置变换传给 `load_obj()`。这里 `diffuse` 是材质类型，同一种类型可以有多份材质，各有自己的编号。

| 阅读位置 | 项目内路径 |
| --- | --- |
| 命令入口 | `src/main.cpp` |
| 场景装配、材质名称与编号的绑定 | `src/scene_init.cpp` |
| 材质 JSON 类型名、参数校验和贴图路径解析 | `src/materials/material_reader.cpp` |
| World 的数据定义 | `src/world.h` |
| Scene 的图元列表、球和三角形的求交 | `src/core/geometry.h`、`src/core/geometry.cpp` |
| OBJ 导入与顶点变换 | `src/io/assets.cpp` |
| P3 图像读入与 sRGB 解码、按 UV 查像素 | `src/textures/texture.cpp` |
| 材质声明、类型枚举、散射接口 | `src/materials/material.h` |
| 漫反射求值、镜面反射、菲涅耳项与玻璃折射 | `src/materials/material.cpp` |
| 发光表面命中和直接光计算 | `src/render/path_integrator.cpp`、`src/render/direct_lighting.cpp` |
| 点光源与面光源的数据定义、采样 | `src/lighting/lights.h`、`src/lighting/lights.cpp` |
| 将面光源登记为灯光和可求交的几何 | `src/world.cpp` |

#### 两处 `objects[0]` 分别是什么

| 取第 0 项 | 取到的数据 | 这一项能回答什么 |
| --- | --- | --- |
| JSON 的 `objects[0]` | 整块石头的摆放记录，含 `mesh`、`position`、`material` | 用哪个模型？整块石头摆在哪里？用哪份材质？ |
| C++ 的 `world.scene.objects[0]` | 第一个 `Triangle`，含三个世界坐标顶点、三个 UV 和材质编号 | 这一个三角面在哪里？射线能否打到它？ |

转换发生在 `src/io/assets.cpp` 的 `load_obj`。加载器为每一条 `f` 构造一个三角形，再把这些三角形逐个追加到几何列表。当前示例有 1 条 JSON 摆放记录、8 条 OBJ 面记录，因此内存里有 8 个图元。

假设在 JSON 里再放一块相同的石头，只改变位置。此时 **JSON 的 `objects[1]` 是第二块完整的石头，C++ 的 `world.scene.objects[1]` 仍是第一块石头的第二个面**。按当前追加顺序，第一块对应下标 0–7，第二块对应 8–15。程序保存了这 16 个面及其材质编号，没有另外保存“物体 → 面范围”或对象 ID。两块石头共用材质时，仅凭材质编号也无法区分它们。

#### 给模型导入颜色贴图

1. 把颜色图存成 ASCII PPM（文件头为 `P3`）。示例使用 `assets/rock.ppm`，是一张 256 × 256 的灰绿色岩石漫反射贴图，带有浅色石英脉。
2. 在漫反射材质中写 `"texture": "../assets/rock.ppm"`。加载器相对于 **JSON 所在目录** 打开图像，按 sRGB 解码为线性 RGB，存入该材质。纯色材质继续使用 `"color": [0.28, 0.31, 0.30]`。物体只需通过 `"material": "stone"` 引用材质。
3. 在 OBJ 中给各面的三个角指定纹理坐标，写法见下面的格式说明。

石头的八个面都已展开到贴图上。射线命中面片时，用命中点的重心坐标插值三个角的 UV，写入 `hit.uv`。漫反射材质通过 `albedo(hit.uv)` 读取对应像素的线性反射率。贴图的 `v=0` 对应图像底边，超出单位区间的坐标循环取样。没有提供 `vt` 的角在现有导入器中使用默认 `(0,0)`。

#### 本项目支持的 OBJ 格式

模型使用 **Wavefront OBJ 的纯文本三角网格子集**。每行一条记录，行首的词决定其余数字的含义。`v`、`vt`、`vn` 各自形成一张独立编号的表，`f` 把这些表中的条目组合成面。

| 标记与写法 | 英文名称 | 一行记录什么 | `assets/rock.obj` 的行数 |
| --- | --- | --- | ---: |
| `v x y z` | geometric vertex | 一个顶点在模型空间中的三维位置 | 6 |
| `vt u v` | texture vertex / texture coordinate | 贴图上的一个二维位置，供面的某个角引用 | 9 |
| `vn nx ny nz` | vertex normal | 一条非零的三维法线方向，可由多个角共用 | 1 |
| `f A B C` | face | 一个三角形，A、B、C 各描述一个角 | 8 |

`rock.obj` 的第一个面是 `f 1/1/1 2/2/1 5/5/1`。以第三个角 `5/5/1` 为例，查第 5 条 `v` 得到三维位置 `(0,1,0)`，查第 5 条 `vt` 得到贴图坐标 `(0.5,0.5)`，查第 1 条 `vn` 得到法线方向。该面的三个角共用这条法线。

**数量关系。** 8 个三角面各有 3 个角，所以文件里一共写了 24 组角索引。这些角反复引用 6 个空间位置。看最后四条 `f` 的最后一个角：`6/6`、`6/7`、`6/8`、`6/9` 都指向石头底部的同一个空间顶点，却分别指向贴图的四个角。因此 `v`、`vt`、`vn` 的数量各自独立。这个文件只有第一个面引用了 `vn`。加载器会校验法线引用，当前平面着色用三角形边向量的叉积计算每个面的法线。

**导出模型时的约定**

- 先写被引用的位置、纹理坐标和法线。各张表的正索引从 1 开始，负索引相对于该行之前已读入的对应表，`-1` 指其最后一项。索引 0 无效。
- 面的每个角支持四种写法：`p`、`p/t`、`p//n`、`p/t/n`。这里 `p`、`t`、`n` 是整数索引。只有位置必需。
- 导出前将多边形三角化。每条 `f` 必须恰有三个角，三个位置须张成非零面积。位置与法线各写三个分量，纹理坐标写两个分量。
- 支持空行与 `#` 注释。`o`、`g`、`s` 行可存在，导入器跳过这些标签。材质和贴图通过场景 JSON 指定，导出时省略 `mtllib`、`usemtl` 等当前加载器不支持的指令。

#### 现有引擎中的材质与光源

| 材质类型 | 光与表面的作用 | 引擎如何使用参数 |
| --- | --- | --- |
| `diffuse` | 理想朗伯漫反射，光向表面上方的半球散射 | 求值时使用命中点的反射率 `albedo(hit.uv) / π`。反射率可来自常量或颜色贴图，采样方向服从余弦加权分布。 |
| `mirror` | 理想镜面反射，反射角等于入射角 | 计算唯一的反射方向，用 `color` 逐通道缩放反射贡献。 |
| `glass` | 在界面上产生镜面反射或折射，全反射时沿反射方向传播 | 用 `ior` 和入射角计算菲涅耳反射概率，折射方向服从斯涅尔定律。当前模型为无色玻璃。 |
| `emissive` | 射线命中表面正面时可获得其发出的光 | `color` 表示发射辐亮度，可大于 1。显式声明的面光源也使用这种材质。 |

**材质实现采用统一函数接口和枚举分支。** 积分器用 `evaluate_bsdf` 查询给定方向的散射值与概率，用 `sample_bsdf` 取得下一条方向、权重和概率。这两个函数按 `Material::kind` 处理相应模型，发光命中由积分器单独处理。新增材质模型时，在 `src/materials/material.h` 中声明类型和参数，在 `src/materials/material.cpp` 中实现散射行为，再在 `src/materials/material_reader.cpp` 中定义对应的 JSON 类型名和字段。

**点光源**由一个空间位置和 RGB 辐射强度定义。在距离 `d` 处，距离衰减项为 `intensity / d²`。**面光源**在平行四边形上采样发光点。给定着色点，光源各处的距离、方向和可见性会不同，因此部分遮挡可以形成软阴影。装配面光源时，引擎为它创建一份发光材质和两个三角形，并把它登记到可直接采样的光源表中。

### 准备求交与画布

`load_scene_file()` 返回后，同一个 `main()` 接着构造两个对象。

```text
main()                            已拿到 World，先准备场景查询，再分配画布
├── RenderScene(std::move(world)) 接管 World，使用默认的 BVH 后端
│   ├── Camera::validate()        检查用于渲染的相机参数
│   └── BVH::build()              计算图元包围盒，按最长轴的中位数递归划分并建树
└── Film(256, 256)                分配 65,536 个线性 RGB 像素，初始值均为 (0, 0, 0)
```

`RenderScene` 持有场景和索引，供 `intersect(ray, ...)` 查询最近命中。`Film` 持有像素数组，256 × 256 是当前入口指定的画布尺寸。两者准备好后，`main()` 调用 `render(scene, film, settings)`。

| 阅读位置 | 项目内路径 |
| --- | --- |
| 移交 World、构造 RenderScene 和 Film | `src/main.cpp` |
| 选择求交后端、按相机快门区间建树 | `src/render_scene.h`、`src/render_scene.cpp` |
| BVH 的包围盒、划分与建树 | `src/acceleration/bvh.cpp` |
| Film 构造函数与像素数组 | `src/render/film.h` |

### 逐像素生成相机射线

`src/render/render.cpp` 在像素 `(x, y)` 内生成两个偏移量，得到归一化画面坐标 `u = (x + 随机数) / 宽`、`v = (y + 随机数) / 高`。`src/render/camera.cpp` 的 `Camera::sample()` 根据 `(u, v)`、画幅宽高比和相机参数生成 `Ray`。这里的 `(u, v)` 表示画面上的位置，物体表面的贴图坐标要等求交后才能得到。

```text
main()
└── render(scene, film, settings)        把画布切成图块，启动工作线程，等待所有图块完成
    └── worker()                         依次领取图块，遍历块内的像素 (x, y)
        ├── 对当前像素重复采样 64 次
        │   ├── Camera::sample()         将像素内的随机位置转换为一条相机射线
        │   └── integrate()              追踪这条射线及其后续反弹，返回一份线性 RGB
        └── film.pixels[y * width + x]   写入 64 份 RGB 的平均值
```

**线程怎样分工？** `std::thread` 是同一个进程里独立执行代码的一条执行流。这里线程领到的工作单位是 **16 × 16 像素的图块**。默认 `threads = 1`，主线程启动一个工作线程来计算整张图，在 `join()` 等它结束。使用多个工作线程时，`next.fetch_add(1)` 为每次领取分配唯一的图块编号。同一像素的所有采样都由领到该块的线程按顺序完成。随机种子取决于全局种子、像素编号和采样编号，因此线程领取图块的顺序不会改变像素的采样序列。

### `integrate()` 怎样追踪一条路径

以射线打到 `forest.json` 中的石头为例。镜头要看到这块石头，需要知道石面朝镜头方向送出了多少光。来自不同方向的入射光要按材质的散射能力和入射角加权，对方向积分。一次 `integrate()` 随机抽取一条路径，给出一份估计。`render()` 在像素内取多份估计的平均值。这是蒙特卡洛积分。石头的漫反射表现来自 `diffuse` 材质，增加采样数能减小随机噪声。镜面材质也使用同样的像素平均过程。[光传输方程](https://pbr-book.org/4ed/Light_Transport_I_Surface_Reflection/The_Light_Transport_Equation)

把一次普通表面命中写成递归关系，就是 `这条路径的贡献 = 本次直接光照 + 散射权重 × 下一段路径的贡献`。代码用循环展开它。读这个循环时，可以跟踪 `ray`（下一次查询用的射线）、`throughput`（沿途累积的 RGB 权重，初值为 1）和 `result`（已经收到的 RGB，初值为 0）。

1. **查最近命中。** `scene.intersect()` 用 BVH 查当前射线。射线飞出场景时，把背景贡献乘上路径权重并累加，随后结束。若穿过 Alpha 未覆盖的部分，就沿原方向继续查找，这次穿越不占反弹次数。若命中发光面，则按朝向和采样权重计入自身发光并结束。
2. **计算命中点的直接光。** 对默认设置下的漫反射石头，`direct_lighting()` 从命中点朝点光源发阴影射线，用可见性、距离衰减、入射角和贴图反射率算出灯的贡献。执行 `result += throughput × 直接光照`。这条阴影射线只用于查询遮挡。
3. **按重要性选反弹方向。** `sample_bsdf()` 对漫反射使用余弦加权半球采样，方向的概率密度为 `cos(θ) / π`，其中 θ 是出射方向与表面法线的夹角。对朗伯漫反射，散射值乘余弦再除以这个采样密度，恰好得到贴图反射率。程序把返回的 `sampled.weight` 逐通道乘进 `throughput`。
4. **决定是否继续。** 从第 4 次散射（`bounce == 3`）起，每次用俄罗斯轮盘赌决定路径是否存活。存活概率 `p` 取 `throughput` 最大通道并限制在 `[0.05, 0.95]`。终止时保留已有的 `result`。存活时把 `throughput` 除以 `p`，补偿只有一部分路径继续采样。用 `ray = spawn(hit, sampled.direction)` 更新射线，进入下一轮，就完成了递归写法里的“追踪下一段”。默认最多散射 16 次，最后一条射线仍可计入背景或发光面。

如果第一跳命中被灯照亮的石头，第二跳就飞进黑色背景，返回值就是第一跳累积的直接光照。四面镜子的测试展示了更深的路径。每次反射乘 0.8，第四跳权重是 `0.8⁴ = 0.4096`。此时存活概率也是 0.4096，存活的路径权重补偿为 1。在白色背景下，大量路径的平均贡献应接近 0.4096。

`RenderSettings::mode` 默认是 `nee`（Next Event Estimation，下一事件估计）。`render()` 把它传给 `integrate()`。在当前漫反射命中点，`integrate()` 调用 `direct_lighting()` 显式采灯，并通过阴影射线判断可见性。选 `mis` 时，光源采样和材质采样都可能找到同一发光面，程序用两者的概率密度计算互补权重。轮盘赌在后面的反弹循环中独立执行，适用于 `bsdf`、`nee` 和 `mis` 三种模式。

| 阅读位置 | 项目内路径 |
| --- | --- |
| 默认采样数、深度、线程数与模式 | `src/render/render.h` |
| 工作线程、图块分配、像素采样与求平均 | `src/render/render.cpp` |
| 从像素内位置生成相机射线 | `src/render/camera.cpp` |
| 路径循环与轮盘赌 | `src/render/path_integrator.cpp` |
| 直接光照与 MIS 权重 | `src/render/direct_lighting.cpp` |
| 漫反射的方向采样、概率密度和返回权重 | `src/materials/material.cpp` |
| 四次反射的轮盘赌验证 | `tests/basic_tests.cpp` 中的 `check_roulette()` |

### 像素平均与保存图像

```text
main()
├── render(scene, film, settings)   每个像素的样本先在线性 RGB 下取平均，写入 Film
└── film.write("path.ppm")          所有工作线程结束后，把整幅画布写入磁盘
```

`src/render/film.cpp` 中的 `Film::write()` 逐通道应用曝光（默认 1）、色调映射 `x / (1 + x)` 和 sRGB 编码，再量化为 0–255 的整数。输出是文本 PPM，前三行分别为 `P3`、`256 256`、`255`，后面每个像素一组 RGB。`assets/rock.ppm` 是材质引用的输入贴图，`path.ppm` 是相机拍到的整幅场景。
