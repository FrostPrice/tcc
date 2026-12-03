#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
Uso:
  bash scripts/unitysplats_viability_v01/analyze_quest_screenshot_sequence_v01.sh \
    --input-dir experiments/.../evidence/RUN_ID/screenshot_sequence \
    --output-dir experiments/.../derived/RUN_ID_visual_v01 \
    --run-id RUN_ID \
    --representation REPRESENTATION_ID

O relatório calcula somente sinais de diagnóstico do framebuffer: luminância,
fração não preta e diferença média entre frames consecutivos. Ele não calcula
PSNR, SSIM, LPIPS, conforto, consistência binocular ou fidelidade percebida.
EOF
}

INPUT_DIR=""
OUTPUT_DIR=""
RUN_ID=""
REPRESENTATION=""

while (($# > 0)); do
    case "$1" in
        --input-dir) INPUT_DIR="$2"; shift 2 ;;
        --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
        --run-id) RUN_ID="$2"; shift 2 ;;
        --representation) REPRESENTATION="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Opção desconhecida: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [[ -z "$INPUT_DIR" || -z "$OUTPUT_DIR" || -z "$RUN_ID" || -z "$REPRESENTATION" ]]; then
    echo "--input-dir, --output-dir, --run-id e --representation são obrigatórios." >&2
    exit 2
fi
if [[ ! -d "$INPUT_DIR" || -e "$OUTPUT_DIR" ]]; then
    echo "Diretório de entrada ausente ou saída já existente." >&2
    exit 2
fi

mapfile -t frames < <(find "$INPUT_DIR" -maxdepth 1 -type f -name 'frame_*.png' -printf '%f\n' | sort)
if (( ${#frames[@]} < 2 )); then
    echo "São necessários pelo menos dois frames PNG para análise temporal." >&2
    exit 2
fi
mkdir -p "$OUTPUT_DIR"
MINIMUM_NONBLACK_FRACTION=0.1
printf 'frame,width,height,luminance_mean,luminance_stddev,nonblack_fraction,is_valid\n' > "$OUTPUT_DIR/per_frame.csv"
printf 'previous_frame,frame,temporal_mean_absolute_difference\n' > "$OUTPUT_DIR/temporal_pairs.csv"
valid_frames=()

for frame in "${frames[@]}"; do
    path="$INPUT_DIR/$frame"
    dimensions="$(identify -format '%w,%h' "$path")"
    luminance="$(magick "$path" -resize '25%' -colorspace Gray -format '%[fx:mean],%[fx:standard_deviation]' info:)"
    nonblack="$(magick "$path" -resize '25%' -colorspace Gray -threshold '1%' -format '%[fx:mean]' info:)"
    is_valid="$(awk -v value="$nonblack" -v threshold="$MINIMUM_NONBLACK_FRACTION" 'BEGIN { print (value >= threshold) ? 1 : 0 }')"
    printf '%s,%s,%s,%s,%s\n' "$frame" "$dimensions" "$luminance" "$nonblack" "$is_valid" >> "$OUTPUT_DIR/per_frame.csv"
    if [[ "$is_valid" == "1" ]]; then
        valid_frames+=("$frame")
    fi
done

if (( ${#valid_frames[@]} < 2 )); then
    echo "Menos de dois frames válidos após excluir imagens quase pretas." >&2
    exit 2
fi
for (( index = 1; index < ${#valid_frames[@]}; index++ )); do
    previous="$INPUT_DIR/${valid_frames[index - 1]}"
    current="$INPUT_DIR/${valid_frames[index]}"
    difference="$(magick "$previous" -resize '25%' -colorspace Gray \( "$current" -resize '25%' -colorspace Gray \) -compose Difference -composite -format '%[fx:mean]' info:)"
    printf '%s,%s,%s\n' "${valid_frames[index - 1]}" "${valid_frames[index]}" "$difference" >> "$OUTPUT_DIR/temporal_pairs.csv"
done

frame_count="${#frames[@]}"
valid_frame_count="${#valid_frames[@]}"
invalid_frame_count="$((frame_count - valid_frame_count))"
mean_temporal_difference="$(awk -F, 'NR > 1 {sum += $3; count += 1} END {if (count) printf "%.9f", sum / count}' "$OUTPUT_DIR/temporal_pairs.csv")"
mean_nonblack_fraction="$(awk -F, 'NR > 1 {sum += $6; count += 1} END {if (count) printf "%.9f", sum / count}' "$OUTPUT_DIR/per_frame.csv")"
printf '{\n  "schema_version": "1.0",\n  "record_type": "quest_framebuffer_sequence_diagnostic",\n  "run_id": "%s",\n  "representation_variant_id": "%s",\n  "frame_count": %s,\n  "valid_frame_count": %s,\n  "invalid_frame_count": %s,\n  "minimum_nonblack_fraction": %s,\n  "downsample": "25 percent per dimension, grayscale",\n  "mean_nonblack_fraction": %s,\n  "mean_temporal_absolute_difference_valid_pairs": %s,\n  "interpretation_limit": "Framebuffer diagnostic only. Nearly black frames are excluded from temporal pairs and reported explicitly. Values can indicate blank frames or frame-to-frame image variation, but do not measure PSNR, SSIM, LPIPS, flicker perceived by the user, binocular consistency, color fidelity or comfort."\n}\n' \
    "$RUN_ID" "$REPRESENTATION" "$frame_count" "$valid_frame_count" "$invalid_frame_count" "$MINIMUM_NONBLACK_FRACTION" "$mean_nonblack_fraction" "$mean_temporal_difference" \
    > "$OUTPUT_DIR/summary.json"
printf 'QUEST_SCREENSHOT_SEQUENCE_ANALYSIS_OK: %s\n' "$OUTPUT_DIR"
