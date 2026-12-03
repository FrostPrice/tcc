#!/usr/bin/env bash
# Generate thesis-ready figures from retained native Quest evidence.
# Usage: bash scripts/unitysplats_viability_v01/prepare_results_figures_v01.sh
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
derived_root="$repository_root/experiments/unitysplats_viability_v01/derived/results_consolidation_v02"
evidence_root="$repository_root/experiments/unitysplats_viability_v01/evidence"
output_root="$repository_root/latex/figuras/resultados"

tradeoff_svg="$derived_root/quest_tradeoff.svg"
baseline="$evidence_root/quest_visual_v05_baseline_fullpose_r01/screenshot_sequence/frame_03.png"
topk_100k="$evidence_root/quest_visual_v05_pruned100k_fullpose_r01/screenshot_sequence/frame_03.png"
topk_50k="$evidence_root/quest_visual_v05_pruned50k_fullpose_r01/screenshot_sequence/frame_03.png"

for input in "$tradeoff_svg" "$baseline" "$topk_100k" "$topk_50k"; do
    [[ -f "$input" ]] || { echo "Arquivo de entrada ausente: $input" >&2; exit 1; }
done

command -v rsvg-convert >/dev/null || { echo "rsvg-convert não encontrado." >&2; exit 1; }
command -v montage >/dev/null || { echo "montage (ImageMagick) não encontrado." >&2; exit 1; }

mkdir -p "$output_root"
rsvg-convert --width 1520 --output "$output_root/quest_tradeoff_v02.png" "$tradeoff_svg"

montage \
    \( "$baseline" -resize '820x430>' -set label 'Baseline — 195.760 gaussianas' \) \
    \( "$topk_100k" -resize '820x430>' -set label 'Poda top-k 100k' \) \
    \( "$topk_50k" -resize '820x430>' -set label 'Poda top-k 50k' \) \
    -tile 1x3 -geometry +14+14 -pointsize 28 -fill black -background white \
    "$output_root/quest_stereo_comparison_v01.png"

echo "RESULTS_FIGURES_OK: $output_root"
