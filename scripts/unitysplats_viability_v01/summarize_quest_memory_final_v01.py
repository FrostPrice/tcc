"""Summarize named OVR Metrics memory counters for the final native five-run series.

Run from any directory with:
    python3 scripts/unitysplats_viability_v01/summarize_quest_memory_final_v01.py
"""

import csv
import glob
import json
from pathlib import Path
from statistics import fmean


ROOT = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
EVIDENCE = ROOT / "evidence"
OUTPUT = ROOT / "derived" / "quest_memory_final_v01"
RUNS = {
    "baseline": range(1, 6),
    "pruned100k": range(1, 6),
    "pruned50k": range(1, 6),
    "splatfacto_big": range(2, 7),
}
COUNTERS = ("app_pss_MB", "app_rss_MB", "app_uss_MB", "app_gpu_physical_MB")


def only_file(pattern: str) -> Path:
    matches = glob.glob(pattern)
    if len(matches) != 1:
        raise ValueError(f"Expected one file for {pattern}; found {len(matches)}")
    return Path(matches[0])


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    per_run = []
    for representation, run_numbers in RUNS.items():
        for number in run_numbers:
            run_id = f"quest_fullpose_perf_v01_{representation}_r{number:02d}"
            directory = EVIDENCE / run_id
            app_path = only_file(str(directory / "app_measurements" / "*.json"))
            ovr_path = only_file(str(directory / "ovr_metrics" / "*.csv"))
            app = json.loads(app_path.read_text(encoding="utf-8"))
            refresh = float(app["xrDisplayRefreshRateHz"])
            with ovr_path.open(newline="", encoding="utf-8-sig") as stream:
                samples = list(csv.DictReader(stream))
            if not samples or not 71.5 <= refresh <= 72.5:
                raise ValueError(f"Missing samples or unexpected refresh rate in {run_id}")
            record = {"representation": representation, "run_id": run_id,
                      "reported_refresh_hz": refresh, "ovr_rows": len(samples)}
            for counter in COUNTERS:
                values = [float(row[counter]) for row in samples if row[counter]]
                if not values:
                    raise ValueError(f"Missing {counter} in {run_id}")
                record[counter] = fmean(values)
            per_run.append(record)

    summary = []
    for representation in RUNS:
        selected = [row for row in per_run if row["representation"] == representation]
        record = {"representation": representation, "runs": len(selected),
                  "reported_refresh_hz": fmean(row["reported_refresh_hz"] for row in selected)}
        for counter in COUNTERS:
            record[counter] = fmean(row[counter] for row in selected)
        summary.append(record)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / "per_run.csv", per_run,
              ["representation", "run_id", "reported_refresh_hz", "ovr_rows", *COUNTERS])
    write_csv(OUTPUT / "summary.csv", summary,
              ["representation", "runs", "reported_refresh_hz", *COUNTERS])


if __name__ == "__main__":
    main()
