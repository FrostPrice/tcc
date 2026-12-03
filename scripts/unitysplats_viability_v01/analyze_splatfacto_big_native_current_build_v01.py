#!/usr/bin/env python3
"""Summarize the five Quest splatfacto-big runs collected under one OS build."""

from __future__ import annotations

import csv
import json
from statistics import fmean, stdev

from analyze_splatfacto_big_native_v01 import EXPERIMENT, load_run, require


RUN_IDS = [f"quest_fullpose_perf_v01_splatfacto_big_r{index:02d}" for index in range(2, 7)]
OUTPUT = EXPERIMENT / "derived" / "quest_splatfacto_big_current_build_five_run_v01"
HISTORICAL_RUN_ID = "quest_visual_v04_splatfacto_big_fullpose_r01"


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Saída já existe; não será sobrescrita: {OUTPUT}")
    runs = [load_run(run_id) for run_id in RUN_IDS]
    os_builds = {run["quest_os_build"] for run in runs}
    require(len(os_builds) == 1, "As cinco runs não usam o mesmo build do Quest")
    require(len({run["apk_sha256"] for run in runs}) == 1, "As cinco runs não usam o mesmo APK")
    means = [run["application_mean_ms"] for run in runs]
    mean_ms = fmean(means)
    summary = {
        "schema_version": "1.0",
        "record_type": "quest_splatfacto_big_current_build_five_run_static_analysis",
        "scene_id": "ns_poster",
        "representation_variant_id": "splatfacto_big_v01",
        "condition_id": "static_reference",
        "run_count": len(runs),
        "quest_os_build": next(iter(os_builds)),
        "apk_sha256": runs[0]["apk_sha256"],
        "application_mean_of_run_means_ms": mean_ms,
        "application_sample_sd_of_run_means_ms": stdev(means),
        "derived_fps_from_mean_interval": 1000.0 / mean_ms,
        "runs": runs,
        "historical_diagnostic_excluded_from_primary_series": HISTORICAL_RUN_ID,
        "limitations": [
            "As cinco runs atuais foram coletadas em sequência próxima; estados térmicos variados não foram controlados.",
            "O FPS derivado do intervalo Unity não mede FPS entregue no display do headset.",
            "A média OVR usa todas as linhas de cada CSV, que não coincidem exatamente com a janela interna de 30 s.",
            "A run histórica de setembro usa outro build do sistema do Quest e permanece fora desta série principal.",
        ],
    }
    OUTPUT.mkdir(parents=True)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    with (OUTPUT / "per_run.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(runs[0]))
        writer.writeheader()
        writer.writerows(runs)
    print(f"QUEST_SPLATFACTO_BIG_CURRENT_BUILD_FIVE_RUN_ANALYSIS_OK: {OUTPUT}")


if __name__ == "__main__":
    main()
