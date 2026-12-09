# Forest Creek Cabin · Track 1 CPU 路径追踪器

本文记录 Basic 版本的命令与目录。当前 JSON 入口见 [README.md](../../README.md)，内置场景现位于 `tests/scenes/`，法线预览场景位于 `src/app/normal_preview.h`。

森林里有两扇亮窗。相机射线可以穿过真实的窗洞命中室内灯面，也可以在溪水上反射树冠和小屋。这张图使用项目自己的几何、木纹、点光、矩形面光与中位数 BVH，以基础 NEE 路径追踪渲染。分辨率为 1280×720，每像素 128 个样本。

![森林溪流与木屋，Basic 成图](../../docs/images/basic-forest.png)

本地 Basic 版本基于上游 `e79fb5a` 完成了材质、光源、求交与场景装配的拆分。在 Windows 的 MinGW-w64 Release 构建上，八套 CTest 通过，19 个场景及额外模式的 47 份输出与重构前逐字节一致。[全部基础项与证据](../../docs/REQUIREMENTS_STATUS.md) · [渲染设置与复现结果](../../docs/BASIC_VALIDATION.md)

## 从一个像素读源码

```text
path_tracer → scene_library → tracer → geometry
                                   └→ Threads::Threads
normal_preview → geometry

forest-v05 工厂 → 可编辑的 World → CLI 设镜头、快门与求交后端
                                → RenderScene 拥有几何，按需建树
像素内抖动 → Camera 发射带时间的 Ray → integrate 求最近命中
          → 材质求值 × 光源样本 × 阴影透射，再采样反弹方向
          → 每条路径返回线性 RGB → render 求像素均值 → Film 写图
```

1. **看场景如何搭成。** 在 `make_forest_v05` 找到窗边的 `add_area`，跟到 `World::add_area`。发光的两个三角形与可抽样的矩形灯共享一个 ID。改屋顶、树冠或相机的默认位置，都从场景工厂入手。[森林工厂](../../tests/scenes/forest_v05.cpp) · [灯面装配](../../src/scene/world.cpp)
2. **跟一条射线。** 从 `render` 的样本循环进入 `integrate`。命中木墙时，积分器向材质查询散射值与方向概率，再向场景查询到灯的透射率。命中玻璃时，材质返回离散的反射或折射事件。光圈、曝光时间与线程数各自在相机或渲染循环生效。[渲染循环](../../src/cpu/render.cpp) · [路径积分](../../src/cpu/path_integrator.cpp) · [材质](../../src/cpu/materials/material.cpp)
3. **换求交后端。** `RenderScene` 在快门定稿后选择线性遍历或中位数 BVH。积分器与阴影射线调用同一个 `intersect`。后续如果研究 SAH，可以从 `split_median` 开始，复用已有节点、遍历及线性参考。[渲染场景](../../src/scene/world.cpp) · [BVH](../../src/accel/bvh_sah.cpp)

## 逐文件地图

三个库是实际的链接边界。目录按功能分组，新增一个材质或一种灯只需实现相应的散射或取样约定。生成的可执行文件、原始 PPM/PFM 和日志位于本地构建目录。

```text
project/
├── .gitignore                     构建产物、临时渲染、日志和 Python 缓存的忽略规则
├── CMakeLists.txt                 三个库、两个程序、八套 CTest 的编译与链接规则
├── README.md                      项目首页与历次版本的运行说明
├── README-zh.md                   中文源码地图、代码阅读路线与运行入口
├── src/
│   ├── app/
│   │   ├── normal_main.cpp                独立法线预览程序，按第一次命中的几何法线着色
│   │   └── path_main.cpp                  路径追踪 CLI，组装场景、确定快门与后端、渲染和输出
│   ├── core/
│   │   ├── ray.h                          射线及时间、命中点/法线/材质 ID、次级射线接口
│   │   ├── sampling.h                     可显式传递状态的随机数采样器
│   │   └── vec3.h                         Vec3、UV、逐通道乘法与有限值判断
│   ├── geometry/
│   │   ├── bvh.cpp                        运动包围盒、最长轴中位数分割与 BVH 最近命中
│   │   ├── bvh.h                          AABB、BVH 节点、构建与遍历接口
│   │   ├── geometry.cpp                   图元求交、UV 插值、线性最近命中与次级射线偏移
│   │   └── geometry.h                     球、三角形、图元集合以及求交接口
│   ├── io/
│   │   ├── assets.cpp                     解析 P3 纹理和三角形 OBJ，处理颜色解码、实例变换及资源路径
│   │   └── assets.h                       OBJ 导入、模型变换与素材路径接口
│   ├── render/
│   │   ├── camera.cpp                     针孔射线、薄透镜采样与快门时间采样
│   │   ├── camera.h                       相机、焦平面、镜头与快门参数
│   │   ├── film.cpp                       显示 PPM 的曝光/色调映射和原始线性 PFM 写出
│   │   ├── film.h                         线性 RGB 像素缓冲区与输出接口
│   │   ├── integrator.cpp                 反弹、显式光源采样、发光命中、路径权重与俄罗斯轮盘赌
│   │   ├── integrator.h                   BSDF、NEE、MIS 三种模式与单条路径积分入口
│   │   ├── render.cpp                     16×16 图块调度、亚像素抖动、样本平均及线程异常传播
│   │   ├── render.h                       采样数、种子、线程数、深度与渲染入口
│   │   ├── render_scene.cpp               拥有图元及所选后端，处理最近命中、光源可见性和多层阴影透射
│   │   ├── render_scene.h                 一次构建、供渲染线程只读的场景与统一求交接口
│   │   ├── world.cpp                      同时登记面光源、发光材质和可相交灯面
│   │   └── world.h                        场景工厂构建的可编辑 World，拥有相机、材质、图元和灯
│   ├── scenes/
│   │   ├── catalog.cpp                    19 个场景名到工厂的映射，也是 CLI 帮助的名称来源
│   │   ├── catalog.h                      SceneEntry，声明注册表、查询、场景创建和帮助输出
│   │   ├── cornell.cpp                    Cornell 箱、玻璃和镜面球、点光/面光变体
│   │   ├── effect_scenes.cpp              搭建景深、运动和五种 alpha 覆盖率的演示场景
│   │   ├── factories.h                    场景侧工厂声明，全部返回尚未构建加速索引的 World
│   │   ├── forest.cpp                     初版 forest / forest-gray，使用木纹和 OBJ 岩石
│   │   ├── forest_v03.cpp                 v0.3 森林及灰模/近景，保留作画面与性能对照
│   │   ├── forest_v05.cpp                 v0.5 森林、灰模与近景，生成木屋、分组树冠、河岸和岩石
│   │   ├── normal_preview.h               法线预览专用的单/多图元场景
│   │   ├── sampling_scene.cpp             漫反射球、镜面球和小面光源，供采样策略对照
│   │   └── texture_scene.cpp              将原创木纹贴到带 UV 的方形表面
│   └── shading/
│       ├── environment.cpp                浮点 PFM 读取、经纬映射、旋转与环境重要性采样
│       ├── environment.h                  HDR 环境图的方向求值、概率及抽样接口
│       ├── lights.cpp                     点光衰减、矩形光的方向概率、灯面与逃逸射线查询
│       ├── lights.h                       点光/矩形光、统一光源样本、光源枚举和背景查询
│       ├── material.cpp                   漫反射、镜面、玻璃、Fresnel 与薄片覆盖率
│       ├── material.h                     材质参数、覆盖率、连续 BSDF 求值与散射抽样协议
│       ├── texture.cpp                    常量色、程序纹理、重复 UV 和最近邻取样
│       └── texture.h                      颜色/数据纹理、像素存储与 UV 取样接口
├── assets/
│   ├── index_cases.obj                OBJ 合法面索引样例，覆盖负索引和不同斜线写法
│   ├── invalid_quad.obj               故意使用四边面的 OBJ，测试导入失败时能否保全原场景
│   ├── leaf-opacity.ppm               叶片覆盖率贴图，按线性数据读取，用来投射叶影
│   ├── rock.obj                       八个三角形的岩石模型，供初版森林和导入测试使用
│   ├── studio-hdr.pfm                 原创浮点环境图，含亮度超过 1 的天空亮斑
│   ├── test_colors.ppm                2×2 已知颜色，用于验证 UV 朝向和颜色解码
│   ├── wood-soft-v05.ppm              降低对比度的木纹，v0.5 木屋使用
│   └── wood.ppm                       原创 256×256 木纹，初版森林与纹理演示使用
├── tests/
│   ├── basic_tests.cpp                半像素覆盖、四次反射 RR 及场景所有权与快门区间回归
│   ├── catalog_tests.cpp              逐一创建 19 个场景，校验唯一名称、帮助、分派和未知名称报错
│   ├── effects_tests.cpp              焦平面、快门、运动包围盒、射线时间和分层 alpha
│   ├── environment_tests.cpp          HDR 的采样与概率、MIS 权重、能量与多线程一致性
│   ├── geometry_tests.cpp             球/三角形求交、退化情形、法线与最近命中
│   ├── pipeline_tests.cpp             纹理、UV、OBJ、变换、发光材质和灯面绑定，只需链接 tracer
│   ├── render_tests.cpp               并行像素一致性、线程异常传播、缺资源诊断和 v0.3 窗洞
│   └── tracer_tests.cpp               BVH 对照线性求交，检查余弦采样、镜面与介质折射
├── tools/
│   ├── compare_builds.py              以相同参数比较两个构建的 PPM、PFM 与法线图，输出差异清单
│   ├── compare_v04_time.py            复用参考图，做近似等时的采样误差比较
│   ├── demo_pack.py                   用已编译的程序生成 basic/all 展示包，保存命令、校验值和日志
│   ├── generate_assets.py             生成原创木纹 wood.ppm 与八面岩石 rock.obj
│   ├── generate_environment.py        生成高动态范围的解析天空 PFM
│   ├── generate_opacity.py            生成带叶脉孔隙的线性覆盖率图
│   ├── generate_wood_v05.py           从原木纹派生低对比度 wood-soft-v05.ppm
│   ├── render_v02.py                  批量生成景深、运动和 alpha 对照图
│   ├── render_v03.py                  生成 v0.3 彩色、灰模、近景和单/多线程对照图
│   ├── render_v05.py                  比较两组环境光参数，记录 v0.5 候选画面
│   ├── render_v05_final.py            复用候选脚本，生成定稿视图、版本对照并检查线程一致性
│   ├── validate_v04.py                用高采样参考和多个种子评估 BSDF、NEE、MIS 的线性误差
│   └── validate_windows.ps1           VS2022 构建、CTest、v0.3 森林线程对照和缺资源检查
└── docs/
    ├── images/
    │   ├── basic-effects.png              景深、运动、分层阴影和抗锯齿的实渲对照
    │   ├── basic-forest.png               本轮 1280×720 基础渲染主图
    │   ├── basic-materials.png            面光/点光、原创纹理和叶影的实渲对照
    │   ├── forest-creek-cabin.png         上一轮保留的 v0.3 场景图
    │   └── hdr-mis.png                    上一轮保留的 HDR/MIS 双球图
    ├── ARCHITECTURE.md                当前装配、求交、材质、光源、渲染接口与扩展约定
    ├── ASSET_SOURCES.md               原创素材生成方法、参考作品和来源记录
    ├── BASIC_VALIDATION.md            本轮构建环境、数值结果、同图回归及复现方法
    ├── DEMO_GUIDE.md                  展示包运行方式、每组图片要观察的现象和 manifest 说明
    ├── MIDTERM_OUTLINE.md             团队两页期中报告的素材与提纲
    ├── PROJECT_PLAN.md                项目目标、里程碑和版本进度
    ├── REQUIREMENTS_STATUS.md         课程基础项到实现、测试和可打开图片的逐项映射
    ├── SCENE_DECOUPLING_VALIDATION.md macOS 上拆分前后的图像对照和注册表验证
    ├── V01_VALIDATION.md              初版森林、纹理/OBJ 管线与 BVH 基准
    ├── V02_VALIDATION.md              景深、运动模糊与 alpha 的开关对照
    ├── V03_VALIDATION.md              v0.3 森林画面、构图和多线程对照
    ├── V04_VALIDATION.md              HDR/MIS 的概率约定、误差统计和局限
    ├── V05_VALIDATION.md              v0.5 的视觉改动、灯光选择、最终渲染参数和测量
    ├── V0_VALIDATION.md               初版路径追踪、Cornell、BVH 和直接光的验收记录
    └── WINDOWS_VALIDATION.md          上游的 MSVC 复现命令、森林及 HDR 小图检查
```

## 两个人一起验收 basic

先用 Cornell 箱看漫反射、镜面、玻璃与两类灯，再在受控场景里每次只改变一个参数。下图的成对样例使用相同镜头和随机种子。抗锯齿一行将同一处球体轮廓等比例放大。

![Cornell、点光、木纹和叶形阴影](../../docs/images/basic-materials.png)

![景深、运动、alpha 覆盖与亚像素采样对照](../../docs/images/basic-effects.png)

数值上，覆盖半个像素的边缘应得到 0.5，实测为 0.498901。四次反射率 0.8 的镜面反射应留下 `0.8⁴ = 0.4096` 的平均辐亮度，启用 RR 后 20,000 条路径的均值为 0.40855。逐项核对的实现和边界见验收表。[基础项验收表](../../docs/REQUIREMENTS_STATUS.md) · [解析测试源码](../../tests/unit/basic_tests.cpp)

## 构建与看图

从仓库根目录运行。Windows 本机使用 MinGW-w64、CMake 和 PowerShell。已有 Visual Studio 2022 的机器可按上游的 MSVC 步骤构建。macOS/Linux 使用本机 C++17 工具链，配置时省略 `-G "MinGW Makefiles"` 和 `-DCMAKE_CXX_COMPILER=g++`，运行程序时省略 `.exe`。[VS2022 步骤](../../docs/WINDOWS_VALIDATION.md)

```powershell
cmake -S . -B build-basic-final -G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=g++
cmake --build build-basic-final --parallel
ctest --test-dir build-basic-final --output-on-failure
.\build-basic-final\path_tracer.exe --help
```

现在就看图可直接打开 [森林 PNG](../../docs/images/basic-forest.png)、[材质与光照 PNG](../../docs/images/basic-materials.png)、[效果对照 PNG](../../docs/images/basic-effects.png)。要在本机重新生成证据，用 Python 3 运行以下命令。脚本会打印此次生成的目录，每张 PPM 的参数、退出码、完整性和校验值都在同目录的 `manifest.json` 中。

```powershell
python tools/demo_pack.py --executable build-basic-final/path_tracer.exe --resources assets --output build-basic-final/demo --suite basic --profile quick
```

`--suite basic --profile full` 用 128 spp 生成主要对照图，森林用 64 spp，单样本边缘对照用 1 spp。两种 basic 展示都使用 NEE 和常量背景。`--suite all` 保留原有的 HDR 环境光与 MIS 展示。直接运行主程序时默认场景是 `cornell`，森林名称为 `forest-v05`。

## 后续分工接口

| 要做的改动 | 入口 | 可以独立核对的结果 |
| --- | --- | --- |
| 添加展示场景 | 场景工厂、注册表、`scene_library` 的源文件清单 | 注册表测试会实际创建所有公开场景，CLI 帮助从同一张表生成 |
| 新增材质或纹理取样 | 材质的 `evaluate_bsdf / sample_bsdf` 与纹理的 `value` | 比较抽样与求值使用的概率，用单灯场景测亮度 |
| 改灯光或采样分布 | `Lighting` 的方向样本、发光命中概率及背景查询 | 检查采样和查询的方向概率一致，复用原有能量与 HDR/MIS 测试 |
| 研究 BVH 构建策略 | 图元包围盒与分割函数 | 先和线性查询核对同一批射线，再分别测建树和渲染时间 |

场景与公共算法之间使用普通 C++ 类型和静态注册表。已有 HDR/MIS 继续随回归运行，bonus 的归属留给实际分工确定。[完整接口约定](../../docs/ARCHITECTURE.md)
