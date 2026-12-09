# 月洞门庭院

根据提供的单张参考图重建的静态建筑场景。相机正对有厚度的月洞门，后院包括青灰抹灰墙、朱漆柱与石柱础、木廊架、花岗岩石凳和错缝铺地。所有 OBJ 和材质贴图均由同目录的脚本生成。格栅、前檐以及画面外的遮光几何共同控制墙面和铺地的投影。

## 渲染

场景包中的 `moon_gate.json` 与 `assets/` 需要保留相对位置。将它们放在本项目的 `scene/reconstructions/moon_gate/` 下，完成 Release 构建后，从项目根目录执行下列命令。渲染器将 `path.ppm` 写入当前目录，已有同名文件时会终止。

**Windows PowerShell**

```powershell
..\tmp\acg-build\cpu\path_tracer.exe --scene .\scene\reconstructions\moon_gate\moon_gate.json --spp 48 --threads 12
```

**macOS**

```sh
../tmp/acg-build/cpu/path_tracer --scene ./scene/reconstructions/moon_gate/moon_gate.json --spp 48 --threads 12
```

JSON 的 `film` 默认为 1920 × 1080。将命令中的 `--spp 48` 换成 `--width 576 --height 384 --spp 12`，即可按参考图的 3:2 构图试渲染。相机的垂直视场固定，16:9 画幅会在两侧多取一些景。

## 文件

- `moon_gate.json` 定义相机、分辨率、对象、材质和光源。
- `assets/*.obj` 为三角网格。门墙与门洞内沿、抹灰墙、柱身与柱础、廊架、石凳和地砖分别建模。
- `assets/*.ppm` 为 P3 颜色贴图，包含灰泥颗粒、木纹、漆面和石材纹理。
- `build_scene.py` 可重新生成模型、贴图和 JSON，依赖 Python、NumPy 和 Pillow。直接渲染使用包内已有资源即可。

