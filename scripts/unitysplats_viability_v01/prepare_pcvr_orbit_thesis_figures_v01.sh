#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source_dir="$repo_dir/experiments/unitysplats_viability_v01/evidence"
output_dir="$repo_dir/latex/figuras/resultados"
command -v magick >/dev/null || { echo 'ImageMagick não encontrado.' >&2; exit 1; }

for variant in baseline pruned100k pruned50k splatfacto_big; do
    for pose in 0000 0072; do
        source_file="$source_dir/desktop_horizon_link_orbit_${variant}_fullcircle_r01/screenshots/pose_${pose}.png"
        output_file="$output_dir/pcvr_orbit_${variant}_pose_${pose}_print_v01.jpg"
        [[ -f "$source_file" ]] || { echo "Captura ausente: $source_file" >&2; exit 1; }
        [[ ! -e "$output_file" ]] || { echo "Figura já existe: $output_file" >&2; exit 1; }
        magick "$source_file" -resize 1200x -strip -quality 88 "$output_file"
        echo "Figura criada: ${output_file#"$repo_dir"/}"
    done
done
