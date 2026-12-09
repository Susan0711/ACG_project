# 基准配置与结果

单张图片由 `apps/offline` 的 `path_tracer` 渲染。要测量一种代码改动带来的效果，才需要运行基准。

`apps/bench/main.cpp` 是可执行程序 `bvh_compare` 的入口，读取场景后调用 `tests/parity/bvh_compare.cpp`。根目录的 `bench/` 用来保存实验说明、配置、结果和分析脚本。目前这里有本说明和 `tools/` 下的历史脚本。

在项目根目录用 PowerShell 运行现有的 BVH 基准：

```powershell
cmake --build ../tmp/acg-build/cpu --target bvh_compare
..\tmp\acg-build\cpu\bvh_compare.exe .\scene\forest.json
```

程序用同一批 10,000 条相机射线测试 median 和 SAH 两种建树策略。`nearest_mismatches` 统计相对逐个图元求交的最近命中差异，`box_tests` 表示检查包围盒的次数，`median_build_ms` 是多次建树耗时的中位数。结果打印到终端。M0 规划的整帧基准还需要统计 Mrays/s、各阶段耗时和 CPU 参考图 PSNR，再输出 CSV 或 JSON。

`tools/render_v*.py`、`validate_v04.py`、`compare_v04_time.py` 用于复现早期版本的画面对照和采样实验。`compare_builds.py` 比较旧版输出，`demo_pack.py` 生成旧版演示包，`validate_windows.ps1` 包含旧版命令行的冒烟测试。复现这些脚本应使用它们对应的历史版本，其中的 `--output` 和内置场景名等参数来自旧接口。
