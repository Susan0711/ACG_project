# 棋局与玻璃静物

这两套场景按单张参考图手工重建。JSON 的 `film` 都是 1920 × 1080，垂直视场固定。原参考图为 3:2，宽屏成图在左右两侧多取景。

## 场景与建模

| 场景 | 模型与成像 |
| --- | --- |
| `fallen_king/fallen_king.json` | 黑王的底座、腰身与冠部由旋转剖面建模，十字顶饰单独挤出。王后、马、象、双盘棋钟和双色木纹棋盘分别建模。黑王以纹理漫反射和部分覆盖的镜面外层近似木器漆面，渐变摄影灯箱形成高光。相机使用薄透镜景深。 |
| `glass_study/glass_study.json` | 玻璃球由外表面、偏心内腔及细接缝组成，玻璃折射率为 1.49。红带是背光板上的分区网格，通过玻璃时由渲染器实际计算折射。地面焦散按穿过四层空气/玻璃界面的光线落点预计算，写入地面贴图。 |

## 复现渲染

解压后保留各 JSON 与同级 `assets/` 的相对位置。下面的示例从项目根目录运行，假定本目录在 `scene/reconstructions/still_lifes/`。每条命令在独立的输出目录运行，渲染器会写出 `path.ppm`。已有同名文件时，选择另一个空目录。

**Windows PowerShell**

```powershell
$root = (Resolve-Path .).Path
$exe = Join-Path $root '../tmp/acg-build/cpu/path_tracer.exe'
foreach ($shot in 'fallen_king', 'glass_study') {
    $samples = if ($shot -eq 'fallen_king') { 64 } else { 160 }
    $scene = Join-Path $root "scene/reconstructions/still_lifes/$shot/$shot.json"
    $out = New-Item -ItemType Directory -Path "render-$shot" -ErrorAction Stop
    Push-Location $out.FullName
    try { & $exe --scene $scene --spp $samples --threads 12 } finally { Pop-Location }
}
```

**macOS**

```sh
root="$PWD"
for shot in fallen_king glass_study; do
    case "$shot" in fallen_king) samples=64 ;; glass_study) samples=160 ;; esac
    mkdir "render-$shot" || exit 1
    (cd "render-$shot" && "$root/../tmp/acg-build/cpu/path_tracer" \
        --scene "$root/scene/reconstructions/still_lifes/$shot/$shot.json" \
        --spp "$samples" --threads 12) || exit 1
done
```

在命令中加上 `--width 576 --height 384` 并将采样数改为 16，可按参考图的 3:2 比例预览。直接渲染只需要现有渲染器与场景资源。重新生成 OBJ、P3 纹理和 JSON 时，使用 Python、NumPy、Pillow 运行 `build_chess.py` 或 `build_glass.py`。棋钟表盘字体随生成机器上可用的字体而定。

