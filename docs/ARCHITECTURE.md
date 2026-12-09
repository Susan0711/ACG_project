# Basic 版渲染器的模块边界（历史记录）

当前工程采用 Q9 布局。现行目录与构建入口见[项目结构](../README.md#项目结构q9)，A、B、C 的实际调用路径见[渲染器阅读指南](RENDERER_GUIDE.md)。下文保留 Basic 阶段的设计与当时的文件名。

场景作者交付一个可编辑的 `World`。应用确定相机、快门、光源和求交后端后，通过 `RenderScene(std::move(world), backend)` 将几何与索引放到同一个对象中。渲染、积分和阴影查询只读这个对象。两位成员可以各自改森林场景或渲染算法，双方约定的是射线、表面命中、材质求值和光源样本这几种数据。[场景装配](../src/render/world.h) · [可渲染场景](../src/render/render_scene.h)

```text
path_tracer → scene_input → tracer
                            ├── acceleration → geometry
                            ├── materials → textures
                            └── Threads::Threads
使用内置场景的回归测试 → scene_library → tracer
normal_preview → geometry
```

| 边界 | 生产者与消费者的约定 | 改动后验证 |
| --- | --- | --- |
| 场景 → World | 工厂只装配图元、材质、灯、默认相机。矩形灯统一调用 `add_area`，它将灯表、发光材质和两个可命中的三角形一次登记。 | `catalog` 构造全部场景，`pipeline` 核对灯面 ID 和未登记光源的发射。 |
| World → RenderScene | 渲染场景拥有自己的图元和相机。选择 BVH 才按最终快门区间构建一次索引，选择 linear 直接遍历。区间外的查询回退到线性求交。编辑几何或快门后，用新描述创建下一份渲染场景。 | `basic` 检查移动球、快门两端、区间外的射线，以及原始场景被修改后的结果。 |
| 积分器 → 材质 | `evaluate_bsdf` 返回连续散射值 f 和立体角密度。`sample_bsdf` 返回方向、已经包含散射/概率补偿的路径权重、概率与离散标记。余弦半球采样的 Lambertian 权重恰好化为反照率。理想镜面和玻璃是离散事件。 | `tracer` 查方向分布、Fresnel、折射和全反射。`pipeline` 验证纹理材质的求值与采样概率。 |
| 积分器 → 灯与可见性 | `Lighting::sample_each` 对每盏灯采样一次，返回方向、辐亮度、距离和概率。点光给出离散概率质量 1，面光和 HDR 使用立体角密度。查阴影时先偏移射线起点、固定光源终点，再沿遮挡层累乘透射率。 | `effects` 检查单层/双层覆盖率。`environment` 校验概率、能量与 MIS 两种采样技术的权重。 |
| 渲染循环 → 积分器 → Film | 每个像素按固定顺序累加样本，随机序列来自种子、像素号、样本号。积分器只返回线性 RGB，Film 在写 PPM 时应用曝光与显示变换，PFM 保留线性值。 | `render` 在不同线程数下比较像素。`basic` 用半个像素的解析覆盖率检验亚像素采样。 |

## 两个人怎样独立扩展

- **加场景**时在 `scene/` 放置 JSON，由加载器装配成 `World`。历史内置场景由回归测试使用，位于 `tests/scenes/`。[场景加载器](../src/scenes/scene_file.cpp) · [测试场景注册表](../tests/scenes/catalog.cpp)
- **加材质**时在 `materials/` 声明参数、实现散射求值与采样，并在 `material_reader.cpp` 定义 JSON 字段。材质读取器随 `scene_input` 编译，运行时的散射代码只接收已解析的材质。[材质接口](../src/materials/material.h) · [材质读取器](../src/materials/material_reader.cpp)
- **换 BVH 分割算法**可从 `split_median` 开始。图元包围盒在一次构建中预先计算。可复用节点、遍历和最近命中规则。两种后端的结果用线性求交对照，性能分别测建树与渲染。[中位数 BVH](../src/acceleration/bvh.cpp)
- **改纹理或灯**时，P3 纹理读取与 UV 取样都在 `textures/texture.cpp`。光源取样与发光面概率在 `lights` 模块，环境贴图的读取、映射与分布在 `environment` 模块。[纹理实现](../src/textures/texture.cpp) · [光源接口](../src/shading/lights.h)

历史的场景注册表拆分以 v0.5 工作树为基准。当前 Basic 的验证另有记录。[第一阶段回归](SCENE_DECOUPLING_VALIDATION.md) · [本次 Basic 验收](BASIC_VALIDATION.md)
