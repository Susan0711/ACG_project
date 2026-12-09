# ACG 渲染器设计草稿

## 已实现 · 用 JSON 配置三项必做效果

景深、Alpha 阴影和运动模糊已接入 `--scene`。三个可运行示例和字段表见 [README](../../README.md#用同一条渲染命令观察三种效果)。下表保留这次评审约定的接口和验收方法。

| 顺序 | 可选 JSON 字段及示例值 | 省略时 | 实现与验收 |
| --- | --- | --- | --- |
| 1. 景深 | 在 `camera` 中写 `"lens_radius": 0.08, "focus_distance": 4.0` | 光圈半径为 0，沿用针孔相机。现有默认对焦距离为 4。 | 在 `src/scene_init.cpp` 读取并校验两个数，沿用 `Camera::sample()`。摆两块前后错开的石头，固定构图，比较针孔与开大光圈的图像。对焦平面上的细节应保持清晰，远离焦平面的轮廓应变模糊。 |
| 2. Alpha 阴影 | 在一份非发光材质中写 `"opacity": 0.5` 或 `"opacity_map": "../assets/leaf-opacity.ppm"`，两者也可组合 | 覆盖率为 1，整片表面遮光。 | 在 `src/materials/material_reader.cpp` 接入已有的 `Material::alpha(uv)`。覆盖率贴图按线性数据读取，路径相对场景 JSON。用单层薄片、点光源和接收阴影的平面检查：50% 覆盖透过一半直接光，两层叠加透过四分之一。 |
| 3. 运动模糊 | 在 `camera` 中成对写 `"shutter_open": 0, "shutter_close": 1`，在需要运动的 `objects[]` 条目中写 `"velocity": [1, 0, 0]` | 快门两端都为 0，物体速度为零。相同的快门起止时间表示在该时刻拍一张静止图。 | 导入时给 OBJ 的每个面传入同一速度，三角形按射线时间求交，BVH 包围盒覆盖快门两端的位置。比较石头在开始、中点、结束三个时刻的命中和整段曝光的图像，同时对照 BVH 与线性求交。 |

光圈半径和对焦距离都用场景长度单位。光圈半径须大于等于 0，对焦距离须大于 0，从相机沿视线量到焦平面。Alpha 的有效覆盖率是常量 `opacity` 乘以命中处的贴图值，范围为 [0, 1]。快门以秒计，关闭时间须大于等于打开时间。物体的 `position` 是 0 秒时的位置，`velocity` 以世界坐标单位每秒计。

三项均已通过 JSON 入口渲染对照场景。原始 `forest.json` 的 PPM 与修改前逐字节一致。HDR 环境光与 MIS 单列为 bonus。

## 早期设计记录

以下记录从内置场景名迁移到 JSON 的最初提案。当时可执行程序接受内置场景名，当前入口以 README 为准。

## 场景输入 · 用户提供什么

目前用 `--scene forest`，是因为初版森林正好引用了 `assets/rock.obj`。`forest` 是注册表里编译进程序的名字。按这个机制增加一个全新布局，需要写 C++、注册名字并重新编译。内置场景便于回归测试。日常摆放物体时，每换一个布局都要编译，会提高创作场景的成本。

**第一阶段的接口提议只有 `--scene <场景文件>`。** 以 `path_tracer --scene scenes/rock.json` 为例，沿用当前的 256 × 256、每像素 64 次采样和默认输出 `path.ppm`。先让一个 OBJ、一种漫反射材质、一台针孔相机和一盏点光源经文件输入走通。等有具体任务需要调某个量，再讨论是否把它开放为参数。这条文件命令需要实现场景加载器后才能运行。

### 场景通常怎么存

场景描述有多种格式。Mitsuba 可以从 XML 引用一个 OBJ。pbrt 使用自己的文本场景语言。glTF 用 JSON 描述场景结构，网格数据可以存入二进制缓冲区，也可以用 GLB 打包。我们暂提议 JSON，是因为在这次 review 中可以直接读出石头放在哪里、由哪盏灯照亮。下面的字段属于我们自己的草案。[Mitsuba 场景格式](https://mitsuba.readthedocs.io/en/stable/src/key_topics/scene_format.html) · [pbrt 文件格式](https://pbrt.org/fileformat-v4) · [glTF 2.0 规范](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)

假设只拍一块石头，`scenes/rock.json` 可以像下面这样写。素材路径相对于场景文件所在目录。

```json
{
  "camera": { "position": [0, 1, 4], "target": [0, 0.3, 0], "fov_degrees": 40 },
  "materials": { "stone": { "type": "diffuse", "color": [0.28, 0.31, 0.30] } },
  "objects": [
    { "mesh": "../assets/rock.obj", "position": [0, 0, 0], "material": "stone" }
  ],
  "lights": [
    { "type": "point", "position": [2, 3, 4], "intensity": [40, 40, 40] }
  ]
}
```

想拍两块石头，就在 `objects` 里再加一条，引用同一个 OBJ，给它另一个位置。想从侧面拍，就改 `camera.position`。加载器负责读文件、解析素材路径和材质引用，把内容装配成已有的 `World`。用已支持的模型和材质摆新场景，只需编辑数据文件。增加一种渲染器尚未支持的材质模型，才涉及扩展着色代码。

### 怎么读这四个字段

- `camera` 决定从哪里看。`position` 是相机所在点，`target` 是注视点，`fov_degrees` 是垂直视场角，单位为度。
- `materials` 给可复用的表面属性命名，`stone` 是用户取的名字，`diffuse` 是加载器需要识别的类型。对象通过名字引用材质，JSON 成员的书写顺序不影响这种关系。
- `objects` 说明取哪个模型、摆在哪儿、用哪种材质。模型顶点留在 OBJ 里。一块石头平移时只改对象的位置。
- `lights` 列出光源。示例中唯一的条目是点光源，`position` 给出位置，`intensity` 给出线性 RGB 三个通道的源强。

第一阶段到这四项为止。比如需要木纹时，可以给材质加纹理引用。需要改变树的朝向时，可以给对象加旋转。画幅、采样数、输出文件名属于一次渲染的设置，目前有默认值。

### 材质和光源在现有引擎里怎样工作

| 引擎的材质类型 | 光打上去会怎样 | 这里的参数怎样解释 |
| --- | --- | --- |
| `diffuse` 漫反射 | 粗糙石头把入射光散向表面外侧的许多方向。理想朗伯模型在相同照明下从不同方向看，表面亮度相同。 | 无纹理时，`color` 是线性 RGB 反射率，物理范围为 0 到 1。`[0.28, 0.31, 0.30]` 指三个通道分别反射入射能量的约 28%、31%、30%。有纹理时，当前实现按 UV 取纹理值。 |
| `mirror` 理想镜面 | 沿相对于法线的镜面反射方向继续追踪。 | `color` 逐通道缩放反射贡献。 |
| `glass` 理想玻璃 | 随入射角与两侧折射率，选择反射或折射。发生全反射时，光线沿反射方向继续。 | `ior` 是折射率。当前玻璃计算使用无色反射和透射权重，`color` 字段不参与玻璃着色。 |
| `emissive` 自发光 | 路径打到发光正面时，可以得到该表面发出的光。 | `color` 表示发射辐亮度，可以大于 1。项目的面光源用这种材质配合几何实现。 |

材质种类见枚举，参数的实际含义要看参与计算的分支。[材质声明](../../src/cpu/materials/material.h#L7) · [反射与折射](../../src/cpu/materials/material.cpp#L24) · [发光命中](../../src/cpu/path_integrator.cpp)

点光源集中在一个位置，向各方向等强发光。代码把源强除以距离平方。以 `intensity = [40, 40, 40]` 为例，在 2 个场景单位处，距离项给出 `[10, 10, 10]`，在 4 个单位处为 `[2.5, 2.5, 2.5]`。之后还要结合表面朝向、反射率和遮挡才能得到像素的一次颜色贡献。[点光源](../../src/cpu/lighting/lights.cpp#L12)

现有引擎还支持有面积、能形成软阴影的面光源，森林木屋的两扇亮窗就是例子。HDR 环境光用贴图表示各个方向的来光。另有常量背景，射线飞出场景时直接读背景色。第一阶段文件示例只用点光源。[亮窗和点光](../../tests/scenes/forest.cpp#L38) · [环境和背景](../../src/cpu/lighting/lights.cpp#L29)

**第一个验收例子**是用同一个已编译程序先拍一块石头，再只改场景文件加第二块、移动相机。两次都应能只传 `--scene` 出图（依照现有输出保护，使用不同的空输出目录）。内置名字保留给已有命令和对照测试。

## 01 · 一条命令怎样变成一次渲染

在 `project` 目录里，观察石头示例可以只写这条命令。程序默认从 `assets` 找素材，输出文件名需要尚未占用。

```powershell
.\build-basic-final\path_tracer.exe --scene forest
```

### 现在的设计

`--scene forest` 选中一段搭建森林的 C++ 代码。场景注册表把名字 `forest` 对应到 `make_forest(false, root)`。这个函数创建一个 `World`，它才是这张图的完整场景描述。[场景注册表](../../tests/scenes/catalog.cpp#L9) · [World 的定义](../../src/scene/world.h)

| 看这块石头时会问什么 | 现在谁给出答案 |
| --- | --- |
| 石头是什么形状？ | `assets/rock.obj` 给出局部坐标中的 6 个顶点和 8 个三角面。 |
| 石头放在哪儿，表面是什么材质？ | `make_forest` 给出每次摆放的缩放、旋转、平移和材质编号 4。它循环 8 次，把同一个模型放到 8 个位置。 |
| 从哪里看，有什么光？ | `make_forest` 把相机放在 `(6, 4.2, 8)`，朝向 `(0, 1, -1)`，视场角为 44°。它也布置了灯光。 |
| 图多大，每个像素算几次？ | 这条命令使用入口的默认值，生成 256 × 256 的图，每像素采样 64 次。 |

代码里的 `Scene` 和日常说的“场景”有一层区别。`World` 包含几何、材质、灯光和相机。它的成员 `world.scene` 只存几何物体，目前支持三角形和球体。想看相机就找 `world.camera`。想追石头的面片就找 `world.scene.objects`。[森林搭建代码](../../tests/scenes/forest.cpp) · [几何类型](../../src/core/geometry.h)

### 一次启动，六步函数调用

这个命令启动一个进程。磁盘输入是现有的 `path_tracer.exe` 和森林引用的 `assets/rock.obj`、`assets/wood.ppm`。图片输出为当前目录的 `path.ppm`，终端还会打印面片数、耗时等统计。中间的世界、射线、交点和像素数组都在同一进程的内存中。

| 步骤 | 当前程序实际调用谁 | 输入 → 输出 |
| --- | --- | --- |
| 1. 解释命令 | [path_main.cpp 的 main](../../apps/offline/main.cpp#L10) 读取 `argc/argv` | 字符串 `--scene forest` → 场景名 `forest` 和本次任务的默认设置 |
| 2. 装配世界，期间读模型 | [catalog.cpp 的 create_scene](../../tests/scenes/catalog.cpp#L33) → [forest.cpp 的 make_forest](../../tests/scenes/forest.cpp#L3) → [assets.cpp 的 load_obj](../../src/scene/assets.cpp#L61)，木纹也在装配时加载 | 场景名、资源目录、OBJ、木纹 → `World`。每次放置石头都给它 8 个面片应用变换并绑定材质 |
| 3. 准备查询和画布 | [RenderScene 构造函数](../../src/scene/world.cpp#L6) → [bvh.cpp 的 BVH::build](../../src/accel/bvh_sah.cpp#L41)，随后 `main` 构造 [Film](../../src/film/film.h#L6) | `World` 和默认加速方式 → 可求交的 `RenderScene`。宽高 → 空白 `Film` |
| 4. 从像素发出一条射线 | [render.cpp 的 render](../../src/cpu/render.cpp#L37) → [camera.cpp 的 Camera::sample](../../src/cpu/camera.cpp#L21) | 当前像素内的随机采样位置、宽高比、相机 → 一条 `Ray`，含起点、方向和时间 |
| 5. 追踪这条射线 | [integrator.cpp 的 integrate](../../src/cpu/path_integrator.cpp#L32) 调用 `RenderScene::intersect`，由 BVH 找到候选物体，再做精确求交。命中石头后调用材质和灯光逻辑 | 射线、场景、随机样本 → 最近交点 `HitRecord`（或未命中）→ 该路径的一次线性 RGB 估计。过程中会查询遮挡、继续反射，或在飞出场景时取背景 |
| 6. 平均并保存 | [render.cpp 的像素累加](../../src/cpu/render.cpp#L40) → `main` 调用 [film.cpp 的 Film::write](../../src/film/film.cpp#L9) | 一个像素的 64 个样本 → `Film.pixels` 中一个平均 RGB。整幅图完成 → 曝光、色调映射、sRGB 编码 → 磁盘上的 `path.ppm` |

第 4、5 步在每个像素的每次采样中反复执行。想追一次命中，接着读 [BVH 遍历](../../src/accel/bvh_sah.cpp#L69)、[三角形求交](../../src/core/geometry.cpp#L19)、[材质](../../src/cpu/materials/material.cpp) 和 [灯光](../../src/cpu/lighting/lights.cpp)。未来的文件入口主要改变第 1、2 步，加载器输出相同的 `World` 后即可复用后面的算法。

### 编译时，头文件和实现怎样连起来

以 `load_obj` 为例。`forest.cpp` 写了 `#include "io/assets.h"`。预处理器把头文件的内容展开到这里，编译器因而看得到 `load_obj` 的声明，知道参数的类型、顺序以及返回类型。函数体写在 `assets.cpp` 中。两个 `.cpp` 各自编译为目标文件，链接器最终把调用和函数定义接起来。头文件也可以包含结构体、模板和内联函数的定义，例如本项目的 `Film` 构造函数。[调用方](../../tests/scenes/forest.cpp#L1) · [声明](../../src/scene/assets.h#L10) · [定义](../../src/scene/assets.cpp#L61)

`path_tracer` 是 CMake 给可执行目标取的名字，入口在 `src/app/path_main.cpp`。在已经配置好的工程里，`cmake --build build-basic-final --target path_tracer` 用源码和依赖库构建出 EXE。这是开发时的构建命令。渲染时直接运行这个 EXE，各个 `.cpp` 里的函数已编译、链接到程序中。[CMake 目标](../../CMakeLists.txt#L31)

### 对入口的判断

入口决定“这次画哪个场景、按什么设置画、写到哪里”，这个职责合理。现有的 `create_scene` 和 `render` 已经能分别做场景装配和渲染。难读的是它们之间的胶水代码，具体有三处。

- **默认值有两个来源。** `RenderSettings` 已经给了采样数、深度、线程数、种子和采样模式的默认值。`main` 又各写了一份，最后还要按字段顺序拼回去。以后想改默认采样数，两个位置容易改漏。[入口初始化](../../apps/offline/main.cpp#L11) · [RenderSettings](../../src/cpu/render.h)
- **相机设置的优先级不一致。** 场景先给相机赋值。入口只在用户传入 `--focus-distance` 时改写对焦距离，却每次都写入镜头半径和快门起止时间。如果以后在森林里预设一个非零镜头半径，运行最短命令时它就会被改回零。[相机覆盖逻辑](../../apps/offline/main.cpp#L83)
- **读者要到调用点才知道哪个参数生效。** 例如 `--mode mis --direct off` 最终用的是 `bsdf`。这个兼容规则藏在调用 `render` 的参数表达式里，旁边还穿插了三角形计数、计时、图像均值和写盘。[渲染调用](../../apps/offline/main.cpp#L98)

### 提议的入口

让 `path_main.cpp` 保留从命令到图片的主线。下面是第一阶段文件入口的伪代码。

```cpp
auto scene_path = parse_scene_path(argc, argv);
World world = load_scene_file(scene_path);
RenderScene scene(std::move(world));
Film film(256, 256);
render(scene, film, RenderSettings{});
film.write("path.ppm");
```

第二行是第一阶段要设计的接口。一个场景文件进去，一个填好的 `World` 出来。文件里相机、物体、材质、灯之间的引用须在这里解析完成。第三行开始复用既有渲染核心。已有演示脚本使用的内置名和旧命令属于兼容范围。

入口负责取路径和启动任务，建议把场景文件加载器放在 `src/scenes/`，复用现有 OBJ 读取、材质、灯光和相机类型。

### 旧 CLI 的参数在项目里做过什么

下表供阅读旧代码和对照脚本使用。新文件入口第一阶段只设计 `--scene`，后续由具体示例决定下一项。

| 使用时机 | 参数和归属 |
| --- | --- |
| 平时出图 | `--scene` 选内置场景。`--output` 指定输出，`--width`、`--height`、`--spp` 改画幅或采样质量。 |
| 调镜头或换环境光 | 镜头半径、对焦距离、快门属于相机。环境贴图、旋转和强度属于灯光。现有入口覆盖相机值的规则见上文。 |
| 复现实验或比较算法 | `--seed` 固定随机采样，`--threads` 控制并行度，`--depth` 限制路径深度，`--mode` 选择采样方法，`--accel` 选择求交方式。旧的 `--direct off` 在解析结束时统一折算成 `bsdf`。 |
| 换资源位置或分析输出 | `--resource-root` 指定资源目录。`--exposure` 控制显示图曝光，`--linear-output` 额外保存线性像素值。 |

现有景深演示脚本用同一场景、同一对焦距离，只改镜头半径就能生成一对比较图。等 review 到景深时，再讨论镜头参数怎样由场景表达。[成对的景深实验](../../bench/tools/demo_pack.py#L18)

### 实现时怎么验收

在同一构建环境下，用相同场景、参数和种子逐字节比较重构前后的 PPM 和 PFM。现有对比脚本覆盖森林、景深、运动模糊和旧命令，并会从 `--help` 提取场景清单，调整帮助排版时也要核对这一步。等做到景深阶段，再用一个预设了非零镜头半径的场景测试优先级。省略参数应保留场景值，显式传 `--lens-radius 0` 应切回针孔相机。[现有构建对比脚本](../../bench/tools/compare_builds.py)
