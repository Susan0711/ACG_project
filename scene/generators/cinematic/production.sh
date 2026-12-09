#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $# != 3 ]]; then
    echo 'Usage: bash production.sh launch-shot rail-shot ice-shot (example 07 08 07)' >&2
    exit 2
fi

launch="scenes/launch/shot-$1.json"
rail="scenes/rail/shot-$2.json"
ice="scenes/ice/shot-$3.json"
tool=(python3 render_cinematic.py)
tracer=$(realpath "${ACG_CINEMATIC_BUILD:-build}/path_tracer")
common=(--tracer "$tracer" --depth 14 --chunk 128)

render() {
    local name=$1 scene=$2 exposure=$3 start=$4 target=$5
    "${tool[@]}" production "production/$name" "${common[@]}" \
        --scene "$scene" --exposure "$exposure" --start "$start" --target "$target"
    "${tool[@]}" export "production/$name"
}

measure() {
    local name=$1 scene=$2 exposure=$3 target=$4
    "${tool[@]}" measurement "measured/$name" "${common[@]}" \
        --scene "$scene" --exposure "$exposure" --target "$target"
}

compare() {
    local name=$1 scene=$2 exposure=$3
    local folder="comparisons/$name"
    local absolute_scene
    absolute_scene=$(realpath "$scene")
    mkdir -p "$folder"
    (
        cd "$folder"
        "$tracer" --scene "$absolute_scene" --backend gpu --width 1280 --height 720 \
            --spp 256 --seed 82001 --depth 14 --exposure "$exposure" --mode mis --bvh sah >render.log 2>&1
    )
}

package() {
    local name=$1 target=$2
    local folder="delivery/$name"
    local hdr="production/$name/final-${target}spp.exr"
    mkdir -p "$folder/timing" "$folder/comparison"
    cp "production/$name"/final-*spp.json "production/$name"/final-*spp.png "$folder/"
    [[ -s "$hdr" ]] || hdr="production/$name/final-${target}spp.pfm"
    cp "$hdr" "$folder/"
    cp "measured/$name/estimate.json" "$folder/timing/"
    for batch in production/"$name"/chunk-*; do
        local id=${batch##*/}
        mkdir -p "$folder/timing/$id"
        cp "$batch/"{render.log,run.json,gpu-memory.csv} "$folder/timing/$id/"
    done
    for side in on off; do
        cp "comparisons/$name-$side/path.ppm" "$folder/comparison/$side.ppm"
        cp "comparisons/$name-$side/render.log" "$folder/comparison/$side.log"
    done
}

date -Is
measure launch "$launch" 1.10 1024
render launch "$launch" 1.10 0 512
measure rail "$rail" 1.12 512
render rail "$rail" 1.12 0 512
measure ice "$ice" 1.17 1024
render ice "$ice" 1.17 0 512
render launch "$launch" 1.10 512 1024
render ice "$ice" 1.17 512 1024

compare launch-on "$launch" 1.10
compare launch-off "scenes/launch/plume-off-$1.json" 1.10
compare rail-on "$rail" 1.12
compare rail-off "scenes/rail/clear-$2.json" 1.12
compare ice-on "$ice" 1.17
compare ice-off "scenes/ice/absorption-off-$3.json" 1.17
package launch 1024
package rail 512
package ice 1024
date -Is
