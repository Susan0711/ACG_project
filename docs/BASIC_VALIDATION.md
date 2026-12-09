# Basic 验收记录 · 2026-11-20

验收对象为以 `e79fb5a4d281c8724f945adbd45cee93721f3bb8` 为基础的本地重构。课程要求与每项实现在 [基础项核对表](REQUIREMENTS_STATUS.md)。本轮在 Intel Core i7-10850H、Windows 10 Enterprise LTSC 21H2 x64 上使用 CMake 4.2.1 和 MinGW-w64 GCC 13.2.0。下面的耗时为单次观察值，部分任务并行执行。

| 实验 | 设置 | 实测结果 |
| --- | --- | --- |
| 全新构建与 CTest | C++17，分别配置 Release 和 Debug，启用全部测试 | 两种配置均 **8/8 通过**。保留七个原有套件，另加 `basic` 解析测试。用只含单个 include 的翻译单元逐一编译，19 个头文件也均可独立包含。 |
| 半像素边缘 | 一个匀亮三角形恰好覆盖像素的一半，8,192 spp | 线性颜色为 **0.498901**，理论为 0.5。单条射线只能取 0 或 1。 |
| RR 能量 | 射线在四片反射率 0.8 的镜面间折返，随后看到单位背景 | 20,000 条路径中 8,171 条存活，存活路径贡献为 1，均值 **0.40855**，理论为 0.8⁴ = 0.4096。 |
| 同机同编译器前后回归 | 19 个公开场景，额外比较 HDR+MIS、HDR+BSDF、线性查询与关闭直接光；固定 seed 19、64×40、12 spp、深度 12 | 23 组 PPM/PFM 和一张 `normal_preview`，共 **47/47 逐字节一致**。 |
| 森林线程一致性 | forest-v05，160×90，8 spp，深度 12，seed 19，NEE，1/4 线程 | PPM 与线性 PFM 均逐字节一致。PPM SHA-256 为 `87a51b88ddc1792d73aeb3b93ccc7b74e79d307622aaf01be4bc4423c494b266`。 |
| 求交后端 | forest-v05 和 motion，32×18，2 spp。运动场景的快门区间为 [−1, 2] | 线性与 BVH 两组 PPM/PFM 均相同。线性模式报告 `bvh_seconds=0`。 |
| CLI 故障路径 | 缺失素材目录、未知场景名、已存在的输出路径 | 三者均以非零状态退出，错误点名对应资源、场景或路径。缺资源时未产生图像。 |
| Basic 展示包 | `--suite basic`，默认 NEE，无 HDR。quick 用 4 线程，full 用 6 线程 | quick **13/13**，full **13/13**；两次均逐文件检查尺寸、像素数量和取值范围。full 耗时约 161 秒。 |
| 旧展示包 | `--suite all --profile quick`，保留 HDR 与 MIS | **13/13** 成功。此前的多种子误差实验记录在 [v0.4 验证](V04_VALIDATION.md)。 |
| 森林主图 | 1280×720，128 spp，8 线程，深度 12，seed 19，曝光 1.35 | 建树 0.017 秒，渲染 393.789 秒。PNG 无损转存并逐像素核对原始 PPM，原始 PPM SHA-256 为 `5eacd773dc4920d27f713feb46bb9ac31ef558a6180b82e1ea130c86ef5cfa8a`。 |

## 看图

- [森林主图](images/basic-forest.png)来自 `forest-v05`，按下方命令渲染。木屋使用原创低对比度木纹，河面为镜面，照明由点光、窗内矩形灯及常量背景提供。场景含 15,593 个三角形和一个球。
- [材质、灯光与纹理](images/basic-materials.png)来自 full 展示包中的 `cornell`、`point`、`wood-uv` 和 `alpha-pattern`。对照 Cornell 箱内灯面、玻璃球后的背景和阴影边缘。
- [景深、运动、覆盖率与抗锯齿](images/basic-effects.png)来自 full 展示包中的四组成对渲染。抗锯齿使用固定时刻的球体，取两张原图左上轮廓的同一块 64×40 像素区域，再用最近邻放大。其余图片仅缩放排版。检查阴影透射率时使用测试中的线性量，显示图已经过色调映射。

## 复现

先按 [中文导读](history/README-zh.md) 的构建命令生成 `path_tracer` 和 `normal_preview`。在仓库根目录的 PowerShell 运行以下命令。构建目录可按机器调整，主图文件名须选尚未使用的路径。

```powershell
ctest --test-dir build-basic-final --output-on-failure
.\build-basic-final\basic_tests.exe
python bench/tools/demo_pack.py --executable build-basic-final/path_tracer.exe --resources assets --output build-basic-final/proof --profile full --suite basic --threads 6
.\build-basic-final\path_tracer.exe --scene forest-v05 --resource-root assets --mode nee --width 1280 --height 720 --spp 128 --depth 12 --seed 19 --threads 8 --exposure 1.35 --output build-basic-final/forest-720p.ppm
```

为复核重构，使用同一平台、同一编译器分别构建基准提交和当前源码，然后将两个可执行文件及共同的资源目录传给比较脚本。基准构建中的 `normal_preview` 要与 `path_tracer` 放在同一目录。保存原图、哈希和差异结果的输出目录须为新目录。

```powershell
python bench/tools/compare_builds.py --reference build-win-v05/path_tracer.exe --candidate build-basic-final/path_tracer.exe --resources assets --output build-basic-final/compare-run-2
```

本机原始记录位于 `build-basic-final/ctest.log`、`regression/comparison.json`、`backend/checks.json`、`forest-720p.log` 以及各展示包的 `manifest.json`，后四类路径均相对同一个构建目录。发布在本页的图与统计方便其他机器无须下载整个构建目录即可查看。MSVC 及 macOS 上对此次重构的重新编译仍待对应工具链验证。
