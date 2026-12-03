#!/usr/bin/env python3
"""Summarize the retained FullPoseOnce Quest performance series."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean
from typing import Any


SERIES = {
    "baseline": {
        "run_prefix": "quest_fullpose_perf_v01_baseline_r",
        "variant_id": "spark_baseline_visual_full_pose_v01",
        "representation_variant_id": "baseline_v01",
    },
    "opacity_topk_100k": {
        "run_prefix": "quest_fullpose_perf_v01_pruned100k_r",
        "variant_id": "spark_opacity_topk_100k_visual_full_pose_v01",
        "representation_variant_id": "opacity_topk_100k_v01",
    },
    "opacity_topk_50k": {
        "run_prefix": "quest_fullpose_perf_v01_pruned50k_r",
        "variant_id": "spark_opacity_topk_50k_visual_full_pose_v01",
        "representation_variant_id": "opacity_topk_50k_v01",
    },
}


def mean_column(rows: list[dict[str, str]], name: str) -> float:
    values = [float(row[name]) for row in rows if row.get(name, "")]
    if not values:
        raise ValueError(f"OVR CSV has no values for {name}.")
    return fmean(values)


def single_file(directory: Path, pattern: str, description: str) -> Path:
    files = sorted(directory.glob(pattern))
    if len(files) != 1:
        raise ValueError(f"Expected exactly one {description} in {directory}; found {len(files)}.")
    return files[0]


def load_run(evidence_dir: Path, label: str, repetition: int) -> dict[str, Any]:
    spec = SERIES[label]
    run_id = f"{spec['run_prefix']}{repetition:02d}"
    run_dir = evidence_dir / run_id
    metadata = json.loads((run_dir / "run_metadata.json").read_text())
    report = json.loads(single_file(run_dir / "app_measurements", "*.json", "application report").read_text())
    marker = json.loads(single_file(run_dir / "visual_evaluation", "tracked_pose_*.json", "tracked-pose marker").read_text())

    if metadata.get("condition_id") != "static_reference":
        raise ValueError(f"Condition mismatch in {run_id}.")
    if report.get("completionReason") != "measurement_window_completed":
        raise ValueError(f"Incomplete application report in {run_id}.")
    for source_name, source in (("application report", report), ("tracked-pose marker", marker)):
        if source.get("variantId") != spec["variant_id"]:
            raise ValueError(f"Variant mismatch in {run_id} {source_name}.")
        if source.get("representationVariantId") != spec["representation_variant_id"]:
            raise ValueError(f"Representation mismatch in {run_id} {source_name}.")
    if report.get("referencePoseAlignmentMode") != "FullPoseOnce" or not report.get("referencePoseAlignmentCompleted"):
        raise ValueError(f"FullPoseOnce was not completed in {run_id} application report.")
    if marker.get("alignmentMode") != "FullPoseOnce" or not marker.get("alignmentCompleted"):
        raise ValueError(f"FullPoseOnce was not completed in {run_id} tracked-pose marker.")

    ovr_index = run_dir / "ovr_metrics_new.txt"
    names = [line.strip() for line in ovr_index.read_text().splitlines() if line.strip()]
    if len(names) != 1:
        raise ValueError(f"Expected exactly one new OVR CSV in {run_id}; found {len(names)}.")
    ovr_path = run_dir / "ovr_metrics" / names[0]
    with ovr_path.open(newline="") as stream:
        ovr_rows = list(csv.DictReader(stream))
    if not ovr_rows:
        raise ValueError(f"OVR CSV has no data rows in {run_id}.")

    interval = report["applicationFrameInterval"]
    return {
        "representation": label,
        "run_id": run_id,
        "apk_sha256": metadata["apk_sha256"],
        "application_mean_ms": interval["meanMs"],
        "application_p95_ms": interval["p95Ms"],
        "application_maximum_ms": interval["maximumMs"],
        "reported_refresh_hz": report["xrDisplayRefreshRateHz"],
        "marker_position_error_unity_units": marker["positionErrorUnityUnits"],
        "marker_rotation_error_degrees": marker["rotationErrorDegrees"],
        "ovr_average_frame_rate": mean_column(ovr_rows, "average_frame_rate"),
        "ovr_app_gpu_time_ms": mean_column(ovr_rows, "app_gpu_time_microseconds") / 1000.0,
        "ovr_stale_frame_count": mean_column(ovr_rows, "stale_frame_count"),
        "ovr_gpu_utilization_percentage": mean_column(ovr_rows, "gpu_utilization_percentage"),
        "ovr_available_memory_mb": mean_column(ovr_rows, "available_memory_MB"),
        "ovr_app_pss_mb": mean_column(ovr_rows, "app_pss_MB"),
        "ovr_app_rss_mb": mean_column(ovr_rows, "app_rss_MB"),
        "ovr_app_uss_mb": mean_column(ovr_rows, "app_uss_MB"),
        "ovr_app_gpu_physical_mb": mean_column(ovr_rows, "app_gpu_physical_MB"),
        "ovr_app_gpu_virtual_mb": mean_column(ovr_rows, "app_gpu_virtual_MB"),
    }


def summarize(label: str, runs: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "representation": label,
        "repetitions": len(runs),
        "application_mean_of_run_means_ms": fmean(run["application_mean_ms"] for run in runs),
        "application_mean_of_run_p95_ms": fmean(run["application_p95_ms"] for run in runs),
        "application_worst_run_maximum_ms": max(run["application_maximum_ms"] for run in runs),
        "ovr_mean_average_frame_rate": fmean(run["ovr_average_frame_rate"] for run in runs),
        "ovr_mean_app_gpu_time_ms": fmean(run["ovr_app_gpu_time_ms"] for run in runs),
        "ovr_mean_stale_frame_count": fmean(run["ovr_stale_frame_count"] for run in runs),
        "ovr_mean_gpu_utilization_percentage": fmean(run["ovr_gpu_utilization_percentage"] for run in runs),
        "ovr_mean_available_memory_mb": fmean(run["ovr_available_memory_mb"] for run in runs),
        "ovr_mean_app_pss_mb": fmean(run["ovr_app_pss_mb"] for run in runs),
        "ovr_mean_app_rss_mb": fmean(run["ovr_app_rss_mb"] for run in runs),
        "ovr_mean_app_uss_mb": fmean(run["ovr_app_uss_mb"] for run in runs),
        "ovr_mean_app_gpu_physical_mb": fmean(run["ovr_app_gpu_physical_mb"] for run in runs),
        "ovr_mean_app_gpu_virtual_mb": fmean(run["ovr_app_gpu_virtual_mb"] for run in runs),
        "mean_marker_position_error_unity_units": fmean(run["marker_position_error_unity_units"] for run in runs),
        "worst_marker_rotation_error_degrees": max(run["marker_rotation_error_degrees"] for run in runs),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--include-50k", action="store_true",
        help="Include the separately collected opacity-topk-50k series.")
    args = parser.parse_args()
    experiment_dir = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
    evidence_dir = experiment_dir / "evidence"
    labels = ("baseline", "opacity_topk_100k", "opacity_topk_50k") if args.include_50k else (
        "baseline", "opacity_topk_100k")
    default_output = "quest_full_pose_performance_with_50k_v01" if args.include_50k else (
        "quest_full_pose_performance_v01")
    output_dir = args.output_dir or experiment_dir / "derived" / default_output
    if output_dir.exists():
        raise FileExistsError(f"Output directory already exists: {output_dir}")

    runs = [load_run(evidence_dir, label, repetition)
            for label in labels for repetition in range(1, 6)]
    summaries = [summarize(label, [run for run in runs if run["representation"] == label])
                 for label in labels]
    output_dir.mkdir(parents=True)
    write_csv(output_dir / "per_run.csv", runs)
    write_csv(output_dir / "summary.csv", summaries)
    (output_dir / "summary.json").write_text(json.dumps({
        "protocol": "full_pose_performance_50k_protocol_v01.json" if args.include_50k else (
            "full_pose_performance_protocol_v01.json"),
        "included_50k_series": args.include_50k,
        "aggregation": "unweighted mean of per-run application and OVR CSV means; worst application maximum retained",
        "summaries": summaries,
    }, indent=2) + "\n")
    print(f"FULL_POSE_PERFORMANCE_ANALYSIS_OK: {output_dir}")


if __name__ == "__main__":
    main()
