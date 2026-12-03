#!/usr/bin/env python3
"""Compare retained raw Quest stationary-control evidence for baseline and 100k PLY."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean


@dataclass(frozen=True)
class Variant:
    label: str
    run_prefix: str
    variant_id: str
    representation_id: str | None
    gaussian_count: int | None


VARIANTS = (
    Variant(
        "Baseline (195.760 splats)", "quest_metrics_v01_static_control_r",
        "spark_automated_static_reference_v01", None, 195760),
    Variant(
        "Poda top-k (100.000 splats)", "quest_metrics_v01_pruned100k_static_r",
        "spark_opacity_topk_100k_automated_static_v01", "opacity_topk_100k_v01", 100000),
)


def mean_column(rows: list[dict[str, str]], name: str) -> float:
    values = [float(row[name]) for row in rows if row.get(name, "")]
    if not values:
        raise ValueError(f"OVR CSV has no values for {name}.")
    return fmean(values)


def load_run(evidence: Path, variant: Variant, repetition: int) -> dict[str, object]:
    run_id = f"{variant.run_prefix}{repetition:02d}"
    run_dir = evidence / run_id
    metadata = json.loads((run_dir / "run_metadata.json").read_text())
    reports = list((run_dir / "app_measurements").glob("*.json"))
    if len(reports) != 1:
        raise ValueError(f"{run_id}: expected one application JSON, found {len(reports)}.")
    report = json.loads(reports[0].read_text())
    for key, expected in (
        ("completionReason", "measurement_window_completed"),
        ("conditionId", "static_reference"),
        ("variantId", variant.variant_id),
        ("representationVariantId", variant.representation_id),
    ):
        if expected is None:
            continue
        if report.get(key) != expected:
            raise ValueError(f"{run_id}: {key} differs from expected value.")
    if (variant.gaussian_count is not None and "representationGaussianCount" in report
            and report["representationGaussianCount"] != variant.gaussian_count):
        raise ValueError(f"{run_id}: unexpected Gaussian count.")
    if not report.get("automatedSequenceStarted"):
        raise ValueError(f"{run_id}: automated stationary sequence did not start.")
    if metadata.get("condition_id") != "static_reference":
        raise ValueError(f"{run_id}: metadata condition differs from static_reference.")

    names = [line.strip() for line in (run_dir / "ovr_metrics_new.txt").read_text().splitlines() if line.strip()]
    if len(names) != 1:
        raise ValueError(f"{run_id}: expected one new OVR CSV, found {len(names)}.")
    ovr_path = run_dir / "ovr_metrics" / names[0]
    with ovr_path.open(newline="") as stream:
        ovr_rows = list(csv.DictReader(stream))
    if not ovr_rows:
        raise ValueError(f"{run_id}: OVR CSV has no rows.")

    interval = report["applicationFrameInterval"]
    return {
        "variant": variant.label,
        "run_id": run_id,
        "apk_sha256": metadata["apk_sha256"],
        "apk_size_bytes": metadata["apk_size_bytes"],
        "application_mean_ms": interval["meanMs"],
        "application_p95_ms": interval["p95Ms"],
        "application_maximum_ms": interval["maximumMs"],
        "ovr_data_rows": len(ovr_rows),
        "ovr_average_frame_rate": mean_column(ovr_rows, "average_frame_rate"),
        "ovr_app_gpu_time_ms": mean_column(ovr_rows, "app_gpu_time_microseconds") / 1000.0,
        "ovr_stale_frame_count": mean_column(ovr_rows, "stale_frame_count"),
        "ovr_gpu_utilization_percentage": mean_column(ovr_rows, "gpu_utilization_percentage"),
    }


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    repository = Path(__file__).resolve().parents[2]
    evidence = repository / "experiments/unitysplats_viability_v01/evidence"
    output = repository / "experiments/pruning_v01/derived/quest_static_comparison_v01"
    output.mkdir(parents=True, exist_ok=True)
    records = [load_run(evidence, variant, repetition)
               for variant in VARIANTS for repetition in range(1, 6)]
    write_csv(output / "per_run.csv", records)

    summaries = []
    for variant in VARIANTS:
        subset = [record for record in records if record["variant"] == variant.label]
        summaries.append({
            "variant": variant.label,
            "gaussian_count": variant.gaussian_count or 195760,
            "repetitions": len(subset),
            "application_mean_of_run_means_ms": fmean(float(row["application_mean_ms"]) for row in subset),
            "application_mean_of_run_p95_ms": fmean(float(row["application_p95_ms"]) for row in subset),
            "application_worst_run_maximum_ms": max(float(row["application_maximum_ms"]) for row in subset),
            "ovr_mean_average_frame_rate": fmean(float(row["ovr_average_frame_rate"]) for row in subset),
            "ovr_mean_app_gpu_time_ms": fmean(float(row["ovr_app_gpu_time_ms"]) for row in subset),
            "ovr_mean_stale_frame_count": fmean(float(row["ovr_stale_frame_count"]) for row in subset),
            "ovr_mean_gpu_utilization_percentage": fmean(float(row["ovr_gpu_utilization_percentage"]) for row in subset),
        })
    write_csv(output / "summary.csv", summaries)
    baseline, pruned = summaries
    lines = [
        "# Comparação estacionária Quest: baseline × poda top-k 100k", "",
        "Derivada exclusivamente dos cinco controles estacionários automatizados de cada representação.",
        "As repetições ocorreram em datas diferentes; os deltas são descritivos, não um teste causal ou estatístico.", "",
        "| Representação | Splats | n | App média (ms) | App p95 médio (ms) | OVR FPS médio | OVR GPU médio (ms) | Stale médio | GPU média (%) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summaries:
        lines.append(
            f"| {row['variant']} | {row['gaussian_count']:,} | {row['repetitions']} | "
            f"{row['application_mean_of_run_means_ms']:.3f} | {row['application_mean_of_run_p95_ms']:.3f} | "
            f"{row['ovr_mean_average_frame_rate']:.2f} | {row['ovr_mean_app_gpu_time_ms']:.3f} | "
            f"{row['ovr_mean_stale_frame_count']:.2f} | {row['ovr_mean_gpu_utilization_percentage']:.2f} |")
    lines += ["", "## Delta descritivo: poda − baseline", "",
              f"- OVR FPS médio: {pruned['ovr_mean_average_frame_rate'] - baseline['ovr_mean_average_frame_rate']:+.2f} FPS.",
              f"- Tempo médio de GPU do OVR: {pruned['ovr_mean_app_gpu_time_ms'] - baseline['ovr_mean_app_gpu_time_ms']:+.3f} ms.",
              f"- Tempo médio de frame da aplicação: {pruned['application_mean_of_run_means_ms'] - baseline['application_mean_of_run_means_ms']:+.3f} ms.",
              "", "Nenhuma das duas séries deve ser descrita como atingindo 72 Hz enquanto a média OVR permanecer abaixo desse valor.", ""]
    (output / "summary.md").write_text("\n".join(lines))
    provenance = {
        "schema_version": "1.0",
        "generator": "scripts/analyze_quest_static_comparison.py",
        "input_series": {
            "baseline": [f"quest_metrics_v01_static_control_r{i:02d}" for i in range(1, 6)],
            "pruned_100k": [f"quest_metrics_v01_pruned100k_static_r{i:02d}" for i in range(1, 6)],
        },
        "validation": "one completed app JSON and one new OVR CSV per run; static automated condition and expected variant. The newer pruned APK also asserts representation and Gaussian count; the retained baseline reports predate those fields.",
        "aggregation": "unweighted mean of each per-run mean; maximum retained only for application maximum",
    }
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"QUEST_PRUNING_STATIC_ANALYSIS_OK: {output}")


if __name__ == "__main__":
    main()
