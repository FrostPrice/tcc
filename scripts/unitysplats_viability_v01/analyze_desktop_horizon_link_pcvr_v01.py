#!/usr/bin/env python3
"""Derive a descriptive PC-VR analysis from validated Windows/Horizon Link evidence.

This script intentionally analyzes one technically valid run per representation.
Frame samples within a run are not treated as independent experimental repeats.
The output is separate from Android/OVR Metrics results.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean, median


@dataclass(frozen=True)
class RunSpec:
    role: str
    label: str
    run_id: str
    variant_id: str
    representation_id: str
    gaussian_count: int


RUNS = (
    RunSpec(
        "comparison_main", "Baseline", "desktop_horizon_link_baseline_fullpose_r05",
        "spark_baseline_visual_full_pose_v01", "baseline_v01", 195760,
    ),
    RunSpec(
        "comparison_main", "Poda top-k 100k", "desktop_horizon_link_pruned100k_fullpose_r01",
        "spark_opacity_topk_100k_visual_full_pose_v01", "opacity_topk_100k_v01", 100000,
    ),
    RunSpec(
        "comparison_main", "Poda top-k 50k", "desktop_horizon_link_pruned50k_fullpose_r01",
        "spark_opacity_topk_50k_visual_full_pose_v01", "opacity_topk_50k_v01", 50000,
    ),
    RunSpec(
        "diagnostic_isolated", "Splatfacto-big", "desktop_horizon_link_splatfacto_big_fullpose_r01",
        "spark_splatfacto_big_visual_full_pose_v01", "splatfacto_big_v01", 470962,
    ),
)

REFRESH_HZ = 72.0
FRAME_BUDGET_MS = 1000.0 / REFRESH_HZ


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        raise ValueError("Cannot calculate a percentile from an empty series.")
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = (len(sorted_values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * (position - lower)


def summarize(values: list[float], prefix: str) -> dict[str, float | int]:
    if not values:
        return {f"{prefix}_sample_count": 0}
    ordered = sorted(values)
    return {
        f"{prefix}_sample_count": len(ordered),
        f"{prefix}_mean": fmean(ordered),
        f"{prefix}_median": median(ordered),
        f"{prefix}_p95": percentile(ordered, 0.95),
        f"{prefix}_maximum": ordered[-1],
        f"{prefix}_minimum": ordered[0],
    }


def read_single_json(directory: Path) -> tuple[Path, dict[str, object]]:
    paths = sorted(directory.glob("*.json"))
    if len(paths) != 1:
        raise ValueError(f"{directory}: expected one JSON file, found {len(paths)}.")
    return paths[0], json.loads(paths[0].read_text(encoding="utf-8"))


def mb(value: float) -> float:
    return value / (1024.0 * 1024.0)


def load_run(evidence_root: Path, spec: RunSpec) -> dict[str, object]:
    directory = evidence_root / spec.run_id
    metadata = json.loads((directory / "run_metadata.json").read_text(encoding="utf-8"))
    build = json.loads((directory / "build_record.json").read_text(encoding="utf-8"))
    metric_path, app = read_single_json(directory / "app_measurements")
    process = json.loads((directory / "process_metrics.json").read_text(encoding="utf-8"))

    expected = {
        "run_id": spec.run_id,
        "variantId": spec.variant_id,
        "representationVariantId": spec.representation_id,
        "representationGaussianCount": spec.gaussian_count,
        "conditionId": "static_reference",
        "completionReason": "measurement_window_completed",
        "referencePoseAlignmentMode": "FullPoseOnce",
    }
    if metadata.get("run_id") != expected["run_id"]:
        raise ValueError(f"{spec.run_id}: metadata run ID differs.")
    for key, value in expected.items():
        if key == "run_id":
            continue
        if app.get(key) != value:
            raise ValueError(f"{spec.run_id}: {key} differs from expected {value!r}.")
    if not app.get("automatedSequenceStarted") or not app.get("referencePoseAlignmentCompleted"):
        raise ValueError(f"{spec.run_id}: automation or FullPoseOnce alignment did not complete.")
    if build.get("buildTarget") != "StandaloneWindows64" or build.get("graphicsApi") != "Direct3D12":
        raise ValueError(f"{spec.run_id}: unexpected Windows build target or graphics API.")
    if build.get("scriptingBackend") != "IL2CPP":
        raise ValueError(f"{spec.run_id}: unexpected scripting backend.")

    intervals = [float(value) for value in app["applicationFrameIntervalMs"]]
    cpu_frames = [float(value) for value in app["unityCpuFrameTimeMs"]]
    gpu_frames = [float(value) for value in app["unityGpuFrameTimeMs"]]
    if not intervals or not cpu_frames or not gpu_frames:
        raise ValueError(f"{spec.run_id}: one or more Unity timing vectors are empty.")

    cpu_samples = [
        sample for sample in process.get("samples", [])
        if sample.get("cpu_utilization_percent_of_host") is not None
        and sample.get("working_set_bytes") is not None
        and sample.get("private_memory_bytes") is not None
    ]
    gpu_samples = [
        sample for sample in process.get("gpu_samples", [])
        if sample.get("gpu_dedicated_usage_bytes") is not None
        and sample.get("gpu_engines")
        and not sample.get("gpu_counter_error")
    ]
    if not cpu_samples or not gpu_samples:
        raise ValueError(f"{spec.run_id}: usable host process samples are absent.")

    record: dict[str, object] = {
        "role": spec.role,
        "label": spec.label,
        "run_id": spec.run_id,
        "variant_id": spec.variant_id,
        "representation_id": spec.representation_id,
        "gaussian_count": spec.gaussian_count,
        "metric_file": str(metric_path.relative_to(evidence_root.parent.parent.parent)),
        "unity_version": app["unityVersion"],
        "platform": app["platform"],
        "graphics_device_name": app["graphicsDeviceName"],
        "graphics_device_type": app["graphicsDeviceType"],
        "xr_display_refresh_rate_hz": float(app["xrDisplayRefreshRateHz"]),
        "frame_budget_ms_72hz": FRAME_BUDGET_MS,
        "interval_within_72hz_budget_count": sum(value <= FRAME_BUDGET_MS for value in intervals),
        "interval_within_72hz_budget_fraction": sum(value <= FRAME_BUDGET_MS for value in intervals) / len(intervals),
        "estimated_hz_from_interval_mean": 1000.0 / fmean(intervals),
        "windows_cpu_sample_count": len(cpu_samples),
        "windows_gpu_sample_count": len(gpu_samples),
        "windows_logical_processor_count": process.get("logical_processor_count"),
        "process_counter_source": process.get("source"),
    }
    record.update(summarize(intervals, "application_interval_ms"))
    record.update(summarize(cpu_frames, "unity_cpu_frame_ms"))
    record.update(summarize(gpu_frames, "unity_gpu_frame_ms"))
    record.update(summarize(
        [float(sample["cpu_utilization_percent_of_host"]) for sample in cpu_samples],
        "windows_process_cpu_percent_of_host",
    ))
    record.update(summarize([mb(float(sample["working_set_bytes"])) for sample in cpu_samples],
                            "windows_working_set_mb"))
    record.update(summarize([mb(float(sample["private_memory_bytes"])) for sample in cpu_samples],
                            "windows_private_memory_mb"))
    record.update(summarize([mb(float(sample["gpu_dedicated_usage_bytes"])) for sample in gpu_samples],
                            "windows_gpu_dedicated_usage_mb"))
    return record


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    repository = Path(__file__).resolve().parents[2]
    evidence_root = repository / "experiments/unitysplats_viability_v01/evidence"
    validation_path = (
        repository / "experiments/unitysplats_viability_v01/derived/"
        "desktop_horizon_link_pcvr_validation_v01/validation.json"
    )
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    if not validation.get("all_technical_captures_valid"):
        raise ValueError("PC-VR technical validation does not approve every configured run.")

    output = repository / "experiments/unitysplats_viability_v01/derived/desktop_horizon_link_pcvr_analysis_v01"
    if output.exists():
        raise FileExistsError(f"Output already exists and will not be overwritten: {output}")
    output.mkdir(parents=True)

    rows = [load_run(evidence_root, spec) for spec in RUNS]
    write_csv(output / "per_run_summary.csv", rows)
    main_rows = [row for row in rows if row["role"] == "comparison_main"]
    baseline, pruned_100k, pruned_50k = main_rows

    lines = [
        "# Análise descritiva PC-VR — Meta Horizon Link", "",
        "Esta análise cobre uma execução técnica válida por representação no Windows via Meta Horizon Link. "
        "Os vetores de frames dentro de uma execução não são repetições independentes; por isso, os deltas são descritivos.", "",
        f"Condição: `static_reference`, pose `FullPoseOnce`, WindowsPlayer, Direct3D12, IL2CPP e refresh reportado de {REFRESH_HZ:.0f} Hz "
        f"(orçamento de {FRAME_BUDGET_MS:.3f} ms).", "",
        "| Representação | Splats | n frames app | Média (ms) | Mediana (ms) | p95 (ms) | Máximo (ms) | Hz estimado | Frames ≤ orçamento 72 Hz |", 
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['label']} ({row['role']}) | {row['gaussian_count']:,} | "
            f"{row['application_interval_ms_sample_count']} | {row['application_interval_ms_mean']:.3f} | "
            f"{row['application_interval_ms_median']:.3f} | {row['application_interval_ms_p95']:.3f} | "
            f"{row['application_interval_ms_maximum']:.3f} | {row['estimated_hz_from_interval_mean']:.2f} | "
            f"{100.0 * row['interval_within_72hz_budget_fraction']:.2f}% |"
        )
    lines += [
        "", "## Deltas descritivos na série principal", "",
        f"- 100k − baseline: {pruned_100k['application_interval_ms_mean'] - baseline['application_interval_ms_mean']:+.3f} ms no intervalo médio; "
        f"{pruned_100k['estimated_hz_from_interval_mean'] - baseline['estimated_hz_from_interval_mean']:+.2f} Hz estimados.",
        f"- 50k − baseline: {pruned_50k['application_interval_ms_mean'] - baseline['application_interval_ms_mean']:+.3f} ms no intervalo médio; "
        f"{pruned_50k['estimated_hz_from_interval_mean'] - baseline['estimated_hz_from_interval_mean']:+.2f} Hz estimados.",
        f"- 50k ficou a {pruned_50k['application_interval_ms_mean'] - FRAME_BUDGET_MS:+.3f} ms do orçamento médio de 72 Hz; "
        f"isso não demonstra estabilidade suficiente por si só, pois p95 e máximo excedem o orçamento.",
        "", "## Limites", "",
        "- Tempos Unity e contadores de processo pertencem ao PC Windows, não ao Android nativo do Quest.",
        "- Não houve CSV OVR novo no Link; ele não integra esta análise.",
        "- Splatfacto-big é diagnóstico isolado e não integra os deltas da série principal.",
        "- A validade técnica não substitui a avaliação humana de fidelidade visual, artefatos e conforto.", "",
    ]
    (output / "summary.md").write_text("\n".join(lines), encoding="utf-8")

    provenance = {
        "schema_version": "1.0",
        "generator": "scripts/analyze_desktop_horizon_link_pcvr_v01.py",
        "scope": "desktop_streaming_diagnostic",
        "technical_validation": str(validation_path.relative_to(repository)),
        "technical_validation_sha256": sha256(validation_path),
        "runs": [spec.run_id for spec in RUNS],
        "comparison_main_runs": [spec.run_id for spec in RUNS if spec.role == "comparison_main"],
        "diagnostic_isolated_runs": [spec.run_id for spec in RUNS if spec.role == "diagnostic_isolated"],
        "frame_budget": {"refresh_hz": REFRESH_HZ, "milliseconds": FRAME_BUDGET_MS},
        "aggregation": "Per-run summaries are calculated directly from raw Unity vectors and Windows process samples. One run per representation: no inter-run inferential statistics.",
        "limitations": [
            "Desktop/Horizon Link diagnostic; not native Quest Android performance.",
            "No new OVR CSV was available during Link sessions.",
            "ADB screenshots are diagnostic images, not per-eye offline fidelity metrics.",
        ],
    }
    (output / "provenance.json").write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"DESKTOP_HORIZON_LINK_PCVR_ANALYSIS_OK: {output}")


if __name__ == "__main__":
    main()
