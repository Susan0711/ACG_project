# 从一个像素读懂 A、B、C

第一次读可以从 `scene/forest.json` 开始。这份场景只有一块石头和一盏点光源。先跟一个像素的一个样本跑通 CPU，再看 GPU 怎样把许多条这样的路径放进队列。README 的 A、B、C 编号对应开发历史，同一张图可以同时使用三个系列里的功能。

## 从场景文件到第一条射线

1. 在 `apps/offline/main.cpp` 找到 `load_scene_file`。加载器解析 JSON、导入 OBJ，按名字找到材质并将材质编号写入图元，返回可编辑的 `World`。如果换成矩形灯，`World::add_area` 会同时登记可采样的光源和两片可被射线命中的发光三角形。[加载器](../src/scene/scene_loader.cpp) · [面光源登记](../src/scene/world.cpp)
2. `main` 读取画幅，然后把 `World` 移给 `RenderScene`。后者持有几何、材质、相机和光源，按快门范围建 BVH。CPU 通过它查询命中和透射率，CUDA 通过它取得上传所需的数据。快门范围影响运动图元的包围盒，因此相机快门和建树有实际依赖。[场景接口](../src/scene/world.h) · [场景准备](../src/scene/world.cpp) · [CPU 表面与阴影查询](../src/cpu/surface.cpp)
3. CPU 的 `render` 分配 16×16 图块。像素编号、样本编号和种子决定随机序列，`camera_sample` 生成带时间的射线。找到石头后，`advance_path` 计算它从点灯收到的直接光，再采样一个散射方向、更新路径权重。路径逃逸或终止时，`integrate` 返回该样本的线性 RGB；所有样本取平均后存入 `Film`。PPM 做曝光与色调映射，PFM 保留线性值，适合比较算法输出。[像素循环](../src/cpu/render.cpp) · [单次反弹](../src/cpu/path_integrator.cpp) · [直接光](../src/cpu/direct_lighting.cpp) · [输出](../src/film/film.cpp)

## A 和 B 在哪里生效

| 原编号 | 跟着一条路径看什么 | 从哪里读 |
| --- | --- | --- |
| A1 · SAH BVH | 建树时选分割位置，求交时跳过未命中的子树。改变树形可以单独比较遍历成本。 | [BVH](../src/accel/bvh_sah.cpp) |
| A2–A3 · HDR、MIS | 同一个环境既能被显式抽样，也能被散射射线击中。两个入口的方向 PDF 决定各自贡献的权重。 | [环境采样](../src/cpu/lighting/environment.cpp) · [权重与直接光](../src/cpu/direct_lighting.cpp) |
| A4–A7 · 均匀雾、自发光、体积与透明表面阴影、高度雾 | 表面前的射线段也能散射或发光。主路径采样碰撞，阴影路径查询沿途透射率；两者都要使用相同的密度分布。 | [介质](../src/cpu/medium.cpp) · [可见性](../src/cpu/surface.cpp) · [高度雾用例](../tests/unit/height_medium_tests.cpp) |
| B1、B4、B6 · Principled、toon、coated | 同一处着色既需对给定方向求值，也需为下一跳采样方向。金属、分档漫反射和涂层都要在这两处满足各自的采样约定。 | [材质实现](../src/cpu/materials/material.cpp) · [GPU 着色](../src/gpu/shading/bsdf_fp32.cuh) |
| B2–B3 · 属性贴图、mipmap | 切线空间法线改变着色方向，粗糙度贴图改变 BSDF；底色纹理的 LOD 随射线足迹变化。可以跟一次倾斜表面的命中，看 UV 如何用于这些查询。 | [表面贴图与足迹](../src/cpu/surface.cpp) · [纹理层级构建](../src/scene/texture.cpp) · [CPU 纹理采样](../src/cpu/textures/texture.cpp) |
| B5 · 色散 | 有色散玻璃时，同一相机样本按红、绿、蓝三波段追踪，分别取回一个颜色通道。GPU 需要在路径结束时判断是否接着跑下一波段。 | [CPU 波段循环](../src/cpu/path_integrator.cpp) · [GPU 的 finish_paths](../src/gpu/kernels/shade.cu) |

## C 如何改变执行方式

| 历史阶段 | CPU 的工作 | GPU 的工作 |
| --- | --- | --- |
| C1 | 持有路径状态、整理批次、处理命中与材质 | 返回每条主射线的最近命中 |
| C2 | 继续负责路径推进，消费每段阴影的透射率 | 遍历整条阴影段，处理透明层，返回一个标量 |
| C3 · 当前 GPU 入口 | 准备场景，调度各阶段，读队列计数与最终帧 | 生成相机射线、处理表面和介质、采光、查阴影、推进路径、累积像素 |

离线程序将 `scene.description()` 传给 `CudaWavefront::upload`，几何、材质、贴图和 BVH 随这个渲染器驻留显存。`render_frame` 接收本帧相机、目标 `Film` 和含每像素采样数的 `RenderSettings`。调用方可以对同一场景换机位再渲染，快门区间须落在已建 BVH 覆盖的范围内。当前每次调用独立计算一张图。交互窗口的跨帧像素累积属于 M2。[帧接口](../src/gpu/renderer.h) · [调度入口](../src/gpu/renderer.cu) · [设备场景上传](../src/gpu/device_scene.cu)

| 阶段 | 跟踪点 |
| --- | --- |
| 生成 | `refill` 用像素、样本编号和种子初始化路径。[generate.cu](../src/gpu/kernels/generate.cu) |
| 求交 | `gather` 收集本轮主射线，`intersect_device` 执行最近命中查询。[intersect.cu](../src/gpu/kernels/intersect.cu) · [遍历](../src/accel/traversal.cu) |
| 着色与阴影 | `classify` 区分表面、介质和逃逸；`light_samples` 逐灯生成阴影段，`resolve_shadows` 结算可见性。[着色](../src/gpu/kernels/shade.cu) · [阴影](../src/gpu/kernels/shadow.cu) |
| 续跑与累积 | `finish_paths` 决定续跑、波段重放或回收槽位；完成的颜色按原顺序累积和归一化。[路径推进](../src/gpu/kernels/shade.cu) · [像素累积](../src/gpu/kernels/accumulate.cu) |

C1/C2 的主机推进实现仍用于回放和数值对照。[参考实现](../tests/parity/host_wavefront.cpp)


## 资源属于谁

| 资源 | 负责人及生命周期 |
| --- | --- |
| JSON、OBJ、材质名解析 | `scene_input` 负责读入。渲染入口接收已经准备好的场景。 |
| 场景与 CPU BVH | `RenderScene` 拥有数据和 BVH。`SceneDesc` 借用几何、材质数组、灯光、相机和介质，允许两端读取同一份场景。 |
| GPU 几何与着色数据 | 离线入口通过 `upload` 创建 renderer，由它持有设备 BVH 和着色数据。对照测试可传入独立的 `CudaBVH`，由测试维持其生命周期。 |
| GPU 的每次渲染 | 当前 `render_frame` 为路径、队列、命中和像素分配临时缓冲，清空后采样，归一化并读回结果，同一实例多次调用会分别开始一张新图。 |
| 主机线性图像 | 调用方持有 `Film`。两条离线路径都写它，输出文件由应用决定。 |

两个后端直接共享相机、场景、采样设置和线性颜色约定。CPU 路径保存 FP64 对象，GPU 上传层把主机场景打包为 FP32。路径仍按 C3 的 `Path` 结构存储，队列计数在每轮读回主机；后续 SoA 和设备端调度有各自的性能与数值验收。保持这两套表示，可以在 GPU 侧调整 BVH 或队列而继续用 CPU 回归。[构建依赖](../CMakeLists.txt) · [设备场景上传](../src/gpu/device_scene.cu)

## 这次重构的验证基准

以 Q9 迁移前的 Windows CPU 可执行文件为基准，包含工作区已有的云雾和介质吸收改动。迁移前后分别渲染 `scene/` 的 14 份 JSON，统一取 64×36、4 spp、深度 8、种子 17、MIS、4 线程。14 张线性 PFM 和 14 张显示 PPM 分别逐字节相同。Linux Release 构建的 15 项 CPU 测试全部通过；迁移后的 BVH 基准在 `forest.json` 上发出 10,000 条相机射线，median 和 SAH 与线性遍历的最近命中差异均为 0。

GPU 使用 Linux、CUDA 12.8.93 和 `CMAKE_CUDA_ARCHITECTURES=120` 编译链接了 CLI 及三个对照程序。本机只有 Intel 核显，设备端数值对照和性能数据需在 NVIDIA 机器上采集。复验时，`cuda_bvh` 查批量求交，`cuda_bounce` 回放一轮路径，`cuda_wavefront` 检查整帧和材质行为。[求交测试](../tests/parity/cuda_bvh_tests.cpp) · [单轮回放](../tests/parity/cuda_bounce_compare.cu) · [整帧对照](../tests/parity/cuda_wavefront_tests.cpp)

## 接下来的实时实验

先锁定灯塔机位、分辨率、spp、深度和种子，分别记录冷启动、场景上传、采样、读回和写图。正式测速关闭 `ACG_CUDA_PROFILE`；单独开启时，阶段计时器会逐段等待 CUDA event。`main_queries` 是主射线查询数，`shadow_slots` 包含空位，两者相加得到的是提交槽位的统计。用线性 PFM 对照画面，再决定是否修改数学精度或 BVH 表示。[离线计时入口](../apps/offline/main.cpp) · [队列与计数](../src/gpu/renderer.cu)

第一版交互可以只做固定分辨率、每帧 1 spp。静态几何和工作缓冲跨帧保留；移动相机时更新设备相机并清空累积；相机停住时递增样本序号，避免重复平均同一组随机样本。以同样的总 spp 对照离线结果。两人分工时，GPU 端负责相机更新、线性帧和完成时刻，显示端负责输入与呈现；后续再给降噪端提供法线、深度与重投影信息。

在加千灯夜景前，先测光源数对帧时间的影响。当前 NEE 遍历全部光源，C3 每组最多处理四盏。一旦多光源成本成为主导，就可以用等时实验比较逐灯 NEE、单灯重要性采样与 ReSTIR DI；同时记录噪声及帧时间。宽 BVH、GPU 建树和远程推流分别针对遍历、冷启动和演示传输，各自用对应的指标验收。
