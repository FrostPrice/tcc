#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
command -v magick >/dev/null || { echo 'ImageMagick não encontrado.' >&2; exit 1; }

for variant in baseline pruned100k pruned50k splatfacto_big; do
    for pose in 0000 0072; do
        source="$repo_root/experiments/unitysplats_viability_v01/evidence/quest_orbit_${variant}_fullcircle_r01/screenshots/pose_${pose}.png"
        output="$repo_root/latex/figuras/resultados/quest_orbit_${variant}_pose_${pose}_print_v01.jpg"
        [[ -f "$source" ]] || { echo "Captura bruta ausente: $source" >&2; exit 1; }
        if [[ -e "$output" ]]; then
            echo "Figura já existe; não será sobrescrita: $output"
            continue
        fi
        magick "$source" -resize 1200x -strip -quality 88 "$output"
        echo "Figura criada: $output"
    done
done
