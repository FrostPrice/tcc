#!/usr/bin/env python3
"""Derive Quest metrics tables and plots from the retained raw evidence only."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class RunSpec:
    condition_id: str
    run_id: str
    ovr_filename: str | None = None


LEGACY_SERIES: tuple[RunSpec, ...] = (
    RunSpec("static_reference", "quest_metrics_v01_static_r01_ovr_retry",
            "br.edu.univali.splatvrlab#UnityPlayerGameActivity-20260829_155552.csv"),
    RunSpec("static_reference", "quest_metrics_v01_static_r02_ovr"),
    RunSpec("static_reference", "quest_metrics_v01_static_r03_ovr"),
    RunSpec("static_reference", "quest_metrics_v01_static_r04_ovr"),
    RunSpec("static_reference", "quest_metrics_v01_static_r05_ovr"),
    RunSpec("continuous_walk", "quest_metrics_v01_walk_r01"),
    RunSpec("continuous_walk", "quest_metrics_v01_walk_r02"),
    RunSpec("continuous_walk", "quest_metrics_v01_walk_r03"),
    RunSpec("continuous_walk", "quest_metrics_v01_walk_r04"),
    RunSpec("continuous_walk", "quest_metrics_v01_walk_r05"),
    RunSpec("snap_turn", "quest_metrics_v01_snapturn_r01"),
    RunSpec("snap_turn", "quest_metrics_v01_snapturn_r02"),
    RunSpec("snap_turn", "quest_metrics_v01_snapturn_r03"),
    RunSpec("snap_turn", "quest_metrics_v01_snapturn_r04"),
    RunSpec("snap_turn", "quest_metrics_v01_snapturn_r05"),
)

PAIRED_SERIES: tuple[RunSpec, ...] = (
    RunSpec("static_reference", "quest_metrics_v01_static_control_r01"),
    RunSpec("static_reference", "quest_metrics_v01_static_control_r02"),
    RunSpec("static_reference", "quest_metrics_v01_static_control_r03"),
    RunSpec("static_reference", "quest_metrics_v01_static_control_r04"),
    RunSpec("static_reference", "quest_metrics_v01_static_control_r05"),
    *LEGACY_SERIES[5:],
)

CONDITION_LABELS = {
    "static_reference": "Estacionária",
    "continuous_walk": "Caminhada automática",
    "snap_turn": "Giro automático",
}


def mean_column(rows: list[dict[str, str]], column: str) -> float:
    values = [float(row[column]) for row in rows if row.get(column, "") != ""]
    if not values:
        raise ValueError(f"OVR CSV has no values for {column}.")
    return fmean(values)


def resolve_ovr_csv(run_dir: Path, spec: RunSpec) -> Path:
    if spec.ovr_filename:
        candidate = run_dir / "ovr_metrics" / spec.ovr_filename
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"Recorded OVR CSV is missing: {candidate}")

    index = run_dir / "ovr_metrics_new.txt"
    names = [line.strip() for line in index.read_text().splitlines() if line.strip()]
    if len(names) != 1:
        raise ValueError(f"Expected exactly one new OVR CSV in {index}; found {len(names)}.")
    candidate = run_dir / "ovr_metrics" / names[0]
    if not candidate.is_file():
        raise FileNotFoundError(f"Indexed OVR CSV is missing: {candidate}")
    return candidate


def load_run(evidence_dir: Path, spec: RunSpec) -> dict[str, Any]:
    run_dir = evidence_dir / spec.run_id
    metadata = json.loads((run_dir / "run_metadata.json").read_text())
    reports = sorted((run_dir / "app_measurements").glob("*.json"))
    if len(reports) != 1:
        raise ValueError(f"Expected exactly one application report in {run_dir}; found {len(reports)}.")
    report = json.loads(reports[0].read_text())
    if metadata["condition_id"] != spec.condition_id:
        raise ValueError(f"Condition mismatch in {spec.run_id} metadata.")
    if report.get("completionReason") != "measurement_window_completed":
        raise ValueError(f"Incomplete application report in {spec.run_id}.")
    if spec.condition_id != "static_reference":
        if report.get("conditionId") != spec.condition_id or not report.get("automatedSequenceStarted"):
            raise ValueError(f"Automated sequence provenance is invalid in {spec.run_id}.")

    ovr_path = resolve_ovr_csv(run_dir, spec)
    with ovr_path.open(newline="") as stream:
        ovr_rows = list(csv.DictReader(stream))
    if not ovr_rows:
        raise ValueError(f"OVR CSV has no data rows: {ovr_path}")

    interval = report["applicationFrameInterval"]
    return {
        "condition_id": spec.condition_id,
        "run_id": spec.run_id,
        "variant_id": report["variantId"],
        "apk_sha256": metadata["apk_sha256"],
        "apk_size_bytes": metadata["apk_size_bytes"],
        "application_sample_count": interval["sampleCount"],
        "application_mean_ms": interval["meanMs"],
        "application_p95_ms": interval["p95Ms"],
        "application_maximum_ms": interval["maximumMs"],
        "reported_refresh_hz": report["xrDisplayRefreshRateHz"],
        "automated_translation_distance_unity_units": report.get(
            "automatedTranslationDistanceUnityUnits", 0.0),
        "automated_snap_turns": report.get("automatedSnapTurnsExecuted", 0),
        "ovr_csv": str(ovr_path.relative_to(evidence_dir.parent)),
        "ovr_data_rows": len(ovr_rows),
        "ovr_average_frame_rate": mean_column(ovr_rows, "average_frame_rate"),
        "ovr_app_gpu_time_ms": mean_column(ovr_rows, "app_gpu_time_microseconds") / 1000.0,
        "ovr_stale_frame_count": mean_column(ovr_rows, "stale_frame_count"),
        "ovr_cpu_utilization_percentage": mean_column(ovr_rows, "cpu_utilization_percentage"),
        "ovr_gpu_utilization_percentage": mean_column(ovr_rows, "gpu_utilization_percentage"),
    }


def aggregate(condition_id: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "condition_id": condition_id,
        "condition_label": CONDITION_LABELS[condition_id],
        "repetitions": len(records),
        "application_mean_of_run_means_ms": fmean(r["application_mean_ms"] for r in records),
        "application_mean_of_run_p95_ms": fmean(r["application_p95_ms"] for r in records),
        "application_worst_run_maximum_ms": max(r["application_maximum_ms"] for r in records),
        "reported_refresh_hz": fmean(r["reported_refresh_hz"] for r in records),
        "ovr_mean_average_frame_rate": fmean(r["ovr_average_frame_rate"] for r in records),
        "ovr_mean_app_gpu_time_ms": fmean(r["ovr_app_gpu_time_ms"] for r in records),
        "ovr_mean_stale_frame_count": fmean(r["ovr_stale_frame_count"] for r in records),
        "ovr_mean_cpu_utilization_percentage": fmean(
            r["ovr_cpu_utilization_percentage"] for r in records),
        "ovr_mean_gpu_utilization_percentage": fmean(
            r["ovr_gpu_utilization_percentage"] for r in records),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_svg(path: Path, summaries: list[dict[str, Any]]) -> None:
    width, height = 780, 360
    left, baseline, chart_height = 90, 292, 210
    max_value = 80.0
    bars = []
    for index, summary in enumerate(summaries):
        x = 145 + index * 205
        value = summary["ovr_mean_average_frame_rate"]
        bar_height = value / max_value * chart_height
        bars.append(
            f'<rect x="{x}" y="{baseline - bar_height:.1f}" width="88" height="{bar_height:.1f}" fill="#2f6f9f"/>'
            f'<text x="{x + 44}" y="{baseline - bar_height - 9:.1f}" text-anchor="middle" class="value">{value:.2f}</text>'
            f'<text x="{x + 44}" y="318" text-anchor="middle" class="label">{escape(summary["condition_label"])}</text>')
    target_y = baseline - 72.0 / max_value * chart_height
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<style>.title{{font:600 18px sans-serif}} .axis,.label{{font:12px sans-serif}} .value{{font:600 13px sans-serif}} .note{{font:11px sans-serif;fill:#444}}</style>
<rect width="100%" height="100%" fill="white"/>
<text x="{left}" y="31" class="title">Quest 3S — média da taxa de frames do OVR Metrics Tool</text>
<line x1="{left}" y1="{baseline}" x2="735" y2="{baseline}" stroke="#222"/>
<line x1="{left}" y1="72" x2="{left}" y2="{baseline}" stroke="#222"/>
<line x1="{left}" y1="{target_y:.1f}" x2="735" y2="{target_y:.1f}" stroke="#b42318" stroke-dasharray="6 4"/>
<text x="738" y="{target_y + 4:.1f}" class="note">72 Hz reportados</text>
<text x="18" y="{target_y + 4:.1f}" class="axis">72</text><text x="18" y="{baseline + 4}" class="axis">0</text>
{''.join(bars)}
<text x="{left}" y="345" class="note">Cada barra é a média não ponderada das médias de cinco CSVs por condição. Dados: quest_metrics_v01.</text>
</svg>'''
    path.write_text(svg)


def write_markdown(path: Path, summaries: list[dict[str, Any]], series_id: str) -> None:
    lines = [
        f"# Resumo derivado das métricas Quest v01 ({series_id})", "",
        "Gerado por `scripts/analyze_quest_metrics_v01.py` a partir dos 15 diretórios "
        "de evidência listados no próprio script. Não altera os dados brutos.", "",
        "| Condição | n | App média (ms) | App p95 médio (ms) | Pior máximo (ms) | OVR FPS médio | OVR GPU médio (ms) | OVR stale médio | GPU média (%) |", 
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summaries:
        lines.append(
            f"| {row['condition_label']} | {row['repetitions']} | "
            f"{row['application_mean_of_run_means_ms']:.3f} | "
            f"{row['application_mean_of_run_p95_ms']:.3f} | "
            f"{row['application_worst_run_maximum_ms']:.3f} | "
            f"{row['ovr_mean_average_frame_rate']:.2f} | "
            f"{row['ovr_mean_app_gpu_time_ms']:.3f} | "
            f"{row['ovr_mean_stale_frame_count']:.2f} | "
            f"{row['ovr_mean_gpu_utilization_percentage']:.2f} |")
    lines += ["", "Todas as médias de FPS do OVR ficaram abaixo da taxa de atualização reportada "
              "(~72 Hz). As condições automatizadas representam carga visual de transformação "
              "da origem, não conforto ou usabilidade da locomoção manual.", ""]
    path.write_text("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--series", choices=("legacy", "paired"), default="paired",
        help="legacy preserva a série estacionária original; paired usa o novo controle estacionário.")
    args = parser.parse_args()
    experiment_dir = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
    evidence_dir = experiment_dir / "evidence"
    series = LEGACY_SERIES if args.series == "legacy" else PAIRED_SERIES
    default_output_name = "quest_metrics_v01" if args.series == "legacy" else "quest_metrics_paired_v01"
    output_dir = args.output_dir or experiment_dir / "derived" / default_output_name
    output_dir.mkdir(parents=True, exist_ok=True)

    records = [load_run(evidence_dir, spec) for spec in series]
    summaries = [aggregate(condition, [r for r in records if r["condition_id"] == condition])
                 for condition in CONDITION_LABELS]
    if any(summary["repetitions"] != 5 for summary in summaries):
        raise ValueError("Each condition must contain exactly five retained repetitions.")

    write_csv(output_dir / "per_run.csv", records)
    write_csv(output_dir / "summary.csv", summaries)
    write_markdown(output_dir / "summary.md", summaries, args.series)
    write_svg(output_dir / "ovr_frame_rate.svg", summaries)
    provenance = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "generator": "scripts/analyze_quest_metrics_v01.py",
        "series_id": args.series,
        "source_run_ids": [spec.run_id for spec in series],
        "aggregation": "unweighted mean of each per-run application or OVR CSV mean; worst maximum retained",
        "outputs": ["per_run.csv", "summary.csv", "summary.md", "ovr_frame_rate.svg"],
    }
    (output_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"QUEST_METRICS_ANALYSIS_OK: {output_dir}")


if __name__ == "__main__":
    main()
