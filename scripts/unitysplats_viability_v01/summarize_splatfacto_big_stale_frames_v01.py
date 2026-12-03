#!/usr/bin/env python3
"""Consolida o contador OVR de quadros obsoletos das cinco execuções nativas atuais."""

import csv
import hashlib
import json
from pathlib import Path
from statistics import fmean


RESULTS = Path(__file__).resolve().parents[2] / "experiments/results/ns_poster_v01"
INPUT = RESULTS / "analysis/quest_splatfacto_big_current_build_five_run_v01/per_run.csv"
OUTPUT = RESULTS / "analysis/splatfacto_big_stale_frames_v01"


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Saída já existe: {OUTPUT}")
    with INPUT.open(newline="", encoding="utf-8") as stream:
        runs = list(csv.DictReader(stream))
    expected = [f"quest_fullpose_perf_v01_splatfacto_big_r{i:02d}" for i in range(2, 7)]
    if [run["run_id"] for run in runs] != expected:
        raise ValueError("A série de cinco execuções atuais está incompleta ou fora de ordem")

    per_run = []
    for run in runs:
        files = list((RESULTS / "quest_native/static" / run["run_id"] / "ovr_metrics").glob("*.csv"))
        if len(files) != 1:
            raise ValueError(f"Esperado um CSV OVR para {run['run_id']}")
        csv_path = files[0]
        if hashlib.sha256(csv_path.read_bytes()).hexdigest() != run["ovr_csv_sha256"]:
            raise ValueError(f"SHA-256 divergente em {csv_path}")
        with csv_path.open(newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != int(run["ovr_csv_row_count"]):
            raise ValueError(f"Contagem de linhas divergente em {csv_path}")
        values = [float(row["stale_frame_count"]) for row in rows if row["stale_frame_count"]]
        if not values:
            raise ValueError(f"Contador ausente em {csv_path}")
        per_run.append({
            "run_id": run["run_id"],
            "ovr_csv_sha256": run["ovr_csv_sha256"],
            "sample_count": len(values),
            "mean_stale_frame_count": fmean(values),
        })

    OUTPUT.mkdir(parents=True)
    with (OUTPUT / "per_run.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(per_run[0]))
        writer.writeheader()
        writer.writerows(per_run)
    result = {
        "scene_id": "ns_poster",
        "representation": "splatfacto_big",
        "source": str(INPUT.relative_to(RESULTS)),
        "aggregation": "unweighted mean of the five per-run means of all available OVR stale_frame_count samples",
        "run_count": len(per_run),
        "mean_stale_frame_count": fmean(row["mean_stale_frame_count"] for row in per_run),
    }
    (OUTPUT / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"STALE_FRAMES_OK: {result['mean_stale_frame_count']:.12f}")


if __name__ == "__main__":
    main()
