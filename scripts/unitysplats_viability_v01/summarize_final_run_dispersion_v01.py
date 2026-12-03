#!/usr/bin/env python3
"""Summarize between-run dispersion for the final fixed-pose Quest/PCVR series."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import fmean, stdev


EXPERIMENT = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
DERIVED = EXPERIMENT / "derived"
EVIDENCE = EXPERIMENT / "evidence"
OUTPUT = DERIVED / "results_dispersion_v01" / "per_representation.csv"
NATIVE_NAMES = ("baseline", "opacity_topk_100k", "opacity_topk_50k")
PCVR_NAMES = {
    "baseline": "baseline",
    "pruned100k": "opacity_topk_100k",
    "pruned50k": "opacity_topk_50k",
    "splatfacto_big": "splatfacto_big",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def summarize(platform: str, representation: str, items: list[dict[str, float]]) -> dict[str, object]:
    if len(items) != 5:
        raise ValueError(f"Expected five runs for {platform}/{representation}; got {len(items)}")

    def result(key: str) -> tuple[float, float]:
        values = [item[key] for item in items]
        return fmean(values), stdev(values)

    interval_mean, interval_sd = result("interval_ms")
    gpu_mean, gpu_sd = result("gpu_ms")
    return {
        "platform": platform,
        "representation": representation,
        "runs": len(items),
        "interval_mean_ms": interval_mean,
        "interval_run_mean_sample_sd_ms": interval_sd,
        "gpu_mean_ms": gpu_mean,
        "gpu_run_mean_sample_sd_ms": gpu_sd,
        "gpu_counter": "OVR app_gpu_time_microseconds" if platform == "quest_native" else "Unity GPU frame time",
    }


def native_rows() -> list[dict[str, object]]:
    rows = read_csv(DERIVED / "quest_full_pose_performance_with_50k_v01" / "per_run.csv")
    groups: dict[str, list[dict[str, float]]] = defaultdict(list)
    for row in rows:
        if row["representation"] in NATIVE_NAMES:
            groups[row["representation"]].append({
                "interval_ms": float(row["application_mean_ms"]),
                "gpu_ms": float(row["ovr_app_gpu_time_ms"]),
            })

    big = read_csv(DERIVED / "quest_splatfacto_big_current_build_five_run_v01" / "per_run.csv")
    expected = [f"quest_fullpose_perf_v01_splatfacto_big_r{number:02d}" for number in range(2, 7)]
    if [row["run_id"] for row in big] != expected:
        raise ValueError("Current-build splatfacto-big run IDs differ from the final series")
    for row in big:
        files = list((EVIDENCE / row["run_id"] / "ovr_metrics").glob("*.csv"))
        if len(files) != 1:
            raise ValueError(f"Expected one OVR CSV for {row['run_id']}")
        gpu_samples = [float(sample["app_gpu_time_microseconds"]) / 1000
                       for sample in read_csv(files[0]) if sample["app_gpu_time_microseconds"]]
        if not gpu_samples:
            raise ValueError(f"No OVR GPU samples for {row['run_id']}")
        groups["splatfacto_big"].append({
            "interval_ms": float(row["application_mean_ms"]),
            "gpu_ms": fmean(gpu_samples),
        })
    return [summarize("quest_native", name, groups[name]) for name in (*NATIVE_NAMES, "splatfacto_big")]


def pcvr_rows() -> list[dict[str, object]]:
    rows = read_csv(DERIVED / "pcvr_windows_59159_no_ovr_reset_analysis_v01" / "per_run_summary.csv")
    groups: dict[str, list[dict[str, float]]] = defaultdict(list)
    for row in rows:
        name = PCVR_NAMES[row["variant"]]
        groups[name].append({
            "interval_ms": float(row["app_interval_mean_ms"]),
            "gpu_ms": float(row["unity_gpu_frame_mean_ms"]),
        })
    return [summarize("pcvr_windows", name, groups[name]) for name in (*NATIVE_NAMES, "splatfacto_big")]


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Will not overwrite existing summary: {OUTPUT}")
    rows = native_rows() + pcvr_rows()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"FINAL_RUN_DISPERSION_OK: {OUTPUT}")


if __name__ == "__main__":
    main()
