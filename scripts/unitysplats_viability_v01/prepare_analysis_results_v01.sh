#!/usr/bin/env bash
set -euo pipefail

# Copia, sem mover nem sobrescrever, as evidências selecionadas para a análise.
# Execute a partir de qualquer diretório: bash scripts/unitysplats_viability_v01/prepare_analysis_results_v01.sh
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(cd "$script_dir/../.." && pwd)"
experiment_dir="$repo_dir/experiments/unitysplats_viability_v01"
results_dir="$repo_dir/experiments/results/ns_poster_v01"

copy_directory() {
    local source_path="$1" target_path="$2"
    if [[ ! -d "$source_path" ]]; then
        echo "Diretório de origem ausente: $source_path" >&2
        exit 1
    fi
    if [[ -e "$target_path" ]]; then
        if ! diff -qr "$source_path" "$target_path" >/dev/null; then
            echo "Cópia existente difere da origem: $target_path" >&2
            exit 1
        fi
        return
    fi
    mkdir -p "$(dirname "$target_path")"
    cp -a "$source_path" "$target_path"
    if ! diff -qr "$source_path" "$target_path" >/dev/null; then
        echo "Falha na verificação da cópia: $target_path" >&2
        exit 1
    fi
    echo "Copiado: ${target_path#"$repo_dir"/}"
}

copy_file() {
    local source_path="$1" target_path="$2"
    if [[ ! -f "$source_path" ]]; then
        echo "Arquivo de origem ausente: $source_path" >&2
        exit 1
    fi
    if [[ -e "$target_path" ]]; then
        if ! cmp -s "$source_path" "$target_path"; then
            echo "Cópia existente difere da origem: $target_path" >&2
            exit 1
        fi
        return
    fi
    mkdir -p "$(dirname "$target_path")"
    cp -a "$source_path" "$target_path"
    if ! cmp -s "$source_path" "$target_path"; then
        echo "Falha na verificação da cópia: $target_path" >&2
        exit 1
    fi
}

for representation in baseline pruned100k pruned50k; do
    for repetition in 01 02 03 04 05; do
        run_id="quest_fullpose_perf_v01_${representation}_r${repetition}"
        copy_directory "$experiment_dir/evidence/$run_id" \
            "$results_dir/quest_native/static/$run_id"
    done
done

# A primeira splatfacto-big preserva seu ID diagnóstico histórico.
copy_directory "$experiment_dir/evidence/quest_visual_v04_splatfacto_big_fullpose_r01" \
    "$results_dir/quest_native/historical/quest_visual_v04_splatfacto_big_fullpose_r01"
for repetition in 02 03 04 05 06; do
    run_id="quest_fullpose_perf_v01_splatfacto_big_r${repetition}"
    copy_directory "$experiment_dir/evidence/$run_id" \
        "$results_dir/quest_native/static/$run_id"
done

for run_id in \
    quest_visual_v05_baseline_fullpose_r01 \
    quest_visual_v05_pruned100k_fullpose_r01 \
    quest_visual_v05_pruned50k_fullpose_r02; do
    copy_directory "$experiment_dir/evidence/$run_id" \
        "$results_dir/quest_native/visual_observation/$run_id"
done

for representation in baseline pruned100k pruned50k splatfacto_big; do
    run_id="quest_orbit_${representation}_fullcircle_r01"
    copy_directory "$experiment_dir/evidence/$run_id" \
        "$results_dir/quest_native/orbit/$run_id"
done

for repetition in 11 12 13 14 15; do
    run_id="desktop_horizon_link_baseline_fullpose_r${repetition}"
    copy_directory "$experiment_dir/evidence/$run_id" \
        "$results_dir/pcvr_windows/static/$run_id"
done
for representation in pruned100k pruned50k; do
    for repetition in 05 06 07 08 09; do
        run_id="desktop_horizon_link_${representation}_fullpose_r${repetition}"
        copy_directory "$experiment_dir/evidence/$run_id" \
            "$results_dir/pcvr_windows/static/$run_id"
    done
done
for repetition in 02 03 04 05 06; do
    run_id="desktop_horizon_link_splatfacto_big_fullpose_r${repetition}"
    copy_directory "$experiment_dir/evidence/$run_id" \
        "$results_dir/pcvr_windows/static/$run_id"
done

for representation in baseline pruned100k pruned50k splatfacto_big; do
    run_id="desktop_horizon_link_orbit_${representation}_fullcircle_r01"
    copy_directory "$experiment_dir/evidence/$run_id" \
        "$results_dir/pcvr_windows/orbit/$run_id"
done

for analysis_id in \
    quest_full_pose_performance_with_50k_memory_v01 \
    pcvr_windows_59159_no_ovr_reset_analysis_v01 \
    pcvr_windows_59159_no_ovr_reset_validation_v01 \
    pcvr_windows_orbit_4variants_v01 \
    quest_splatfacto_big_five_run_v01 \
    quest_splatfacto_big_current_build_five_run_v01 \
    results_consolidation_v02 \
    results_consolidation_v03 \
    results_dispersion_v01; do
    copy_directory "$experiment_dir/derived/$analysis_id" \
        "$results_dir/analysis/$analysis_id"
done

for filename in \
    orbit_native_variants_validation_v01.md \
    splatfacto_big_quest_static_diagnostic_v01.json \
    splatfacto_big_offline_comparison_v01.json; do
    copy_file "$experiment_dir/evidence/$filename" "$results_dir/analysis/$filename"
done
copy_file "$experiment_dir/pcvr_windows_59159_no_ovr_reset_series_v01.json" \
    "$results_dir/analysis/pcvr_windows_59159_no_ovr_reset_series_v01.json"

copy_directory "$repo_dir/experiments/baseline_v01/exp_ns_poster_baseline_v01/evaluation" \
    "$results_dir/offline/baseline_evaluation"
copy_directory "$repo_dir/experiments/colab/records/exp_ns_poster_pruned_eval_v01/evaluation" \
    "$results_dir/offline/pruned_evaluation"
copy_directory "$repo_dir/experiments/colab/records/exp_ns_poster_splatfacto_big_v01/evaluation" \
    "$results_dir/offline/splatfacto_big_evaluation"
copy_directory "$repo_dir/experiments/colab/records/exp_ns_poster_validate_colab_v01/evaluation" \
    "$results_dir/offline/colab_clean_run_evaluation"

echo "Resultados copiados e conferidos em: $results_dir"
