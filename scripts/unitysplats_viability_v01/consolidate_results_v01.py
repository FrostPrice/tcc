#!/usr/bin/env python3
"""Create reproducible final-result tables from retained experiment evidence.

Run from the repository root:
    python3 scripts/unitysplats_viability_v01/consolidate_results_v01.py

The script only reads raw manifests/evidence and creates a new derived directory.
It intentionally identifies splatfacto-big as a single-run diagnostic rather than
pooling it with the five-repetition Quest performance series.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import fmean
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT_ROOT = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
OUTPUT_DIR = EXPERIMENT_ROOT / "derived" / "results_consolidation_v02"


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def require(value: Any, message: str) -> Any:
    if not value:
        raise ValueError(message)
    return value


def representation_rows() -> list[dict[str, Any]]:
    baseline = read_json(REPO_ROOT / "experiments/baseline_v01/exp_ns_poster_baseline_v01/manifest.json")
    scale = read_json(REPO_ROOT / "experiments/colab/records/exp_ns_poster_scale_reg_v01/manifest.json")
    big = read_json(REPO_ROOT / "experiments/colab/records/exp_ns_poster_splatfacto_big_v01/manifest.json")
    pruned100 = read_json(REPO_ROOT / "experiments/pruning_v01/manifest.json")
    pruned50 = read_json(REPO_ROOT / "experiments/pruning_50k_v01/manifest.json")
    pruned_evaluation = read_json(
        REPO_ROOT / "experiments/colab/records/exp_ns_poster_pruned_eval_v01/evaluation/summary.json"
    )
    evaluations = {item["variant_id"]: item for item in pruned_evaluation["variants"]}

    def trained(label: str, manifest: dict[str, Any], variant: str) -> dict[str, Any]:
        model = manifest["models"]["splatfacto"]
        metrics = model["metrics"]
        splat = model["gaussian_splat"]
        return {
            "representation": label,
            "representation_variant_id": variant,
            "derivation": "trained_splatfacto",
            "offline_psnr": metrics["psnr"],
            "offline_ssim": metrics["ssim"],
            "offline_lpips": metrics["lpips"],
            "gaussian_count": splat["gaussian_count"],
            "ply_size_bytes": splat["size_bytes"],
            "ply_sha256": splat["sha256"],
            "training_duration_seconds": model["training_duration_seconds"],
            "offline_metric_scope": "same 13 held-out poster images",
        }

    def pruned(label: str, manifest: dict[str, Any], variant: str) -> dict[str, Any]:
        source = manifest["input"]
        output = manifest["output"]
        evaluation = evaluations[variant]
        if evaluation["source_ply_sha256"] != output["sha256"]:
            raise ValueError(f"Offline evaluation hash mismatch for {variant}.")
        if evaluation["gaussian_count"] != output["gaussian_count"] or evaluation["test_image_count"] != 13:
            raise ValueError(f"Offline evaluation scope mismatch for {variant}.")
        metrics = evaluation["metrics"]
        return {
            "representation": label,
            "representation_variant_id": variant,
            "derivation": "deterministic_opacity_topk_from_baseline",
            "offline_psnr": metrics["psnr"],
            "offline_ssim": metrics["ssim"],
            "offline_lpips": metrics["lpips"],
            "gaussian_count": output["gaussian_count"],
            "ply_size_bytes": output["size_bytes"],
            "ply_sha256": output["sha256"],
            "training_duration_seconds": "",
            "offline_metric_scope": "same 13 held-out poster images; post-export PLY replacement",
        }

    rows = [
        trained("baseline", baseline, "baseline_v01"),
        pruned("opacity_topk_100k", pruned100, "opacity_topk_100k_v01"),
        pruned("opacity_topk_50k", pruned50, "opacity_topk_50k_v01"),
        trained("scale_regularization", scale, "scale_regularization_v01"),
        trained("splatfacto_big", big, "splatfacto_big_v01"),
    ]
    if rows[0]["gaussian_count"] != 195760 or rows[-1]["gaussian_count"] != 470962:
        raise ValueError("Unexpected baseline or splatfacto-big Gaussian count.")
    return rows


def performance_rows() -> list[dict[str, Any]]:
    summary = read_json(
        EXPERIMENT_ROOT / "derived/quest_full_pose_performance_with_50k_v01/summary.json"
    )
    summaries = {item["representation"]: item for item in summary["summaries"]}
    expected = {"baseline", "opacity_topk_100k", "opacity_topk_50k"}
    if set(summaries) != expected or any(item["repetitions"] != 5 for item in summaries.values()):
        raise ValueError("The retained Quest series must contain five valid runs per representation.")

    big = read_json(EXPERIMENT_ROOT / "evidence/splatfacto_big_quest_static_diagnostic_v01.json")
    app = big["application_frame_time"]
    if big["decision"]["outcome"] != "reject_for_standalone_performance":
        raise ValueError("Unexpected splatfacto-big decision.")

    rows: list[dict[str, Any]] = []
    for label in ("baseline", "opacity_topk_100k", "opacity_topk_50k"):
        item = summaries[label]
        rows.append({
            "representation": label,
            "sample_kind": "five_run_series",
            "repetitions": item["repetitions"],
            "application_frame_time_ms": item["application_mean_of_run_means_ms"],
            "application_frame_time_p95_ms": item["application_mean_of_run_p95_ms"],
            "application_fps_from_frame_time": 1000.0 / item["application_mean_of_run_means_ms"],
            "ovr_average_frame_rate": item["ovr_mean_average_frame_rate"],
            "ovr_app_gpu_time_ms": item["ovr_mean_app_gpu_time_ms"],
            "ovr_stale_frame_count": item["ovr_mean_stale_frame_count"],
            "decision": "retained_comparative_series",
        })
    rows.append({
        "representation": "splatfacto_big",
        "sample_kind": "single_static_diagnostic",
        "repetitions": 1,
        "application_frame_time_ms": app["mean_ms"],
        "application_frame_time_p95_ms": app["p95_ms"],
        "application_fps_from_frame_time": app["derived_mean_fps"],
        "ovr_average_frame_rate": "",
        "ovr_app_gpu_time_ms": "",
        "ovr_stale_frame_count": "",
        "decision": big["decision"]["outcome"],
    })
    return rows


def qualitative_rows() -> list[dict[str, Any]]:
    baseline = read_json(EXPERIMENT_ROOT / "evidence/quest_visual_observation_v01_baseline_r01/observer_report.json")
    pruned = read_json(EXPERIMENT_ROOT / "evidence/quest_pruned100k_sort_diagnostic_v01_r01/observer_report.json")
    big = read_json(EXPERIMENT_ROOT / "evidence/splatfacto_big_quest_static_diagnostic_v01.json")
    return [
        {
            "representation": "baseline",
            "evidence_run_id": baseline["run_id"],
            "observation": "Chair geometry acceptable; background distortion and flicker observed.",
            "scope": "operator observation, fixed full-pose condition",
        },
        {
            "representation": "opacity_topk_100k",
            "evidence_run_id": pruned["run_id"],
            "observation": "Substantial background distortion remained; chair structure acceptable with flicker and texture artifacts.",
            "scope": "operator observation, per-renderer-sort diagnostic; not a performance result",
        },
        {
            "representation": "splatfacto_big",
            "evidence_run_id": big["run_id"],
            "observation": big["decision"]["qualitative_visual_assessment"]["observation"],
            "scope": "operator observation, fixed full-pose condition; one run",
        },
    ]


def write_svg(path: Path, rows: list[dict[str, Any]]) -> None:
    width, height, margin = 760, 430, 78
    points = []
    max_count = max(float(row["gaussian_count"]) for row in rows if row["representation"] != "scale_regularization")
    max_fps = 65.0
    performance = {row["representation"]: row for row in performance_rows()}
    labels = {"baseline": "Baseline", "opacity_topk_100k": "100k", "opacity_topk_50k": "50k", "splatfacto_big": "Big"}
    colors = {"baseline": "#2457a6", "opacity_topk_100k": "#2f855a", "opacity_topk_50k": "#7c3aed", "splatfacto_big": "#c2410c"}
    for key in labels:
        count = next(row["gaussian_count"] for row in rows if row["representation"] == key)
        fps = performance[key]["application_fps_from_frame_time"]
        x = margin + (float(count) / max_count) * (width - 2 * margin)
        y = height - margin - (float(fps) / max_fps) * (height - 2 * margin)
        points.append((key, x, y, fps, count))
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#172033}.axis{stroke:#475569;stroke-width:1}.grid{stroke:#cbd5e1;stroke-width:1;stroke-dasharray:4 4}</style>',
        f'<line class="axis" x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}"/>',
        f'<line class="axis" x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}"/>',
        f'<text x="{width/2}" y="{height-20}" text-anchor="middle" font-size="14">Número de Gaussianas</text>',
        f'<text x="20" y="{height/2}" text-anchor="middle" font-size="14" transform="rotate(-90 20 {height/2})">FPS derivado do frame time</text>',
    ]
    for fps in (0, 30, 60):
        y = height - margin - (fps / max_fps) * (height - 2 * margin)
        lines.extend([f'<line class="grid" x1="{margin}" y1="{y:.1f}" x2="{width-margin}" y2="{y:.1f}"/>', f'<text x="{margin-10}" y="{y+5:.1f}" text-anchor="end" font-size="12">{fps}</text>'])
    for key, x, y, fps, count in points:
        lines.extend([f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{colors[key]}"/>', f'<text x="{x:.1f}" y="{y-12:.1f}" text-anchor="middle" font-size="12">{labels[key]}: {fps:.1f}</text>', f'<text x="{x:.1f}" y="{height-margin+18}" text-anchor="middle" font-size="11">{int(count):,}</text>'])
    lines.append('<text x="78" y="28" font-size="12">Séries baseline/100k/50k: média de 5 execuções; Big: diagnóstico único.</text>')
    lines.append('</svg>')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_latex(path: Path, representations: list[dict[str, Any]], performance: list[dict[str, Any]]) -> None:
    by_representation = {row["representation"]: row for row in representations}
    lines = [
        "% Generated by consolidate_results_v01.py; do not edit manually.",
        "\\begin{tabular}{lrrrr}",
        "\\hline",
        "Representação & Gaussianas & PLY (MB) & FPS (frame time) & Série Quest \\\\",
        "\\hline",
    ]
    labels = {"baseline": "Baseline", "opacity_topk_100k": "Top-k 100k", "opacity_topk_50k": "Top-k 50k", "splatfacto_big": "Splatfacto-big"}
    for row in performance:
        rep = by_representation[row["representation"]]
        series = "5 repetições" if row["repetitions"] == 5 else "1 diagnóstico"
        lines.append(
            f"{labels[row['representation']]} & {int(rep['gaussian_count']):,} & "
            f"{float(rep['ply_size_bytes']) / 1_000_000:.2f} & "
            f"{float(row['application_fps_from_frame_time']):.2f} & {series} \\\\")
    lines.extend(["\\hline", "\\end{tabular}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    if OUTPUT_DIR.exists():
        raise FileExistsError(f"Output directory already exists: {OUTPUT_DIR}")
    representations = representation_rows()
    performance = performance_rows()
    qualitative = qualitative_rows()
    OUTPUT_DIR.mkdir(parents=True)
    write_csv(OUTPUT_DIR / "representation_quality.csv", representations)
    write_csv(OUTPUT_DIR / "quest_performance.csv", performance)
    write_csv(OUTPUT_DIR / "qualitative_observations.csv", qualitative)
    write_svg(OUTPUT_DIR / "quest_tradeoff.svg", representations)
    write_latex(OUTPUT_DIR / "quest_tradeoff_table.tex", representations, performance)
    (OUTPUT_DIR / "summary.json").write_text(json.dumps({
        "schema_version": "1.0",
        "record_type": "derived_results_consolidation",
        "scene_id": "ns_poster",
        "offline_evaluation_scope": "13 held-out images where metrics are present",
        "quest_performance_scope": "FullPoseOnce static_reference on Meta Quest 3S",
        "representations": representations,
        "quest_performance": performance,
        "qualitative_observations": qualitative,
        "interpretation_limits": [
            "Top-k variants are post-export deterministic opacity selections; the retained PLY parameters were rendered with the baseline Splatfacto pipeline and the same 13 held-out images.",
            "Splatfacto-big is one controlled diagnostic and is not aggregated with five-run performance series.",
            "Qualitative observations describe the fixed poster scene and pose; they do not generalize to arbitrary scenes.",
        ],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"RESULTS_CONSOLIDATION_OK: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
