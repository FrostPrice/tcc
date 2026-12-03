#!/usr/bin/env python3
"""Consolidate final Quest/PCVR static series without altering historical outputs."""

from __future__ import annotations

import csv
import html
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from statistics import fmean, stdev

from consolidate_results_v01 import qualitative_rows, representation_rows


ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
DERIVED = EXPERIMENT / "derived"
OUTPUT = DERIVED / "results_consolidation_v03"
FIGURES = ROOT / "latex" / "figuras" / "resultados"
LABELS = ("baseline", "opacity_topk_100k", "opacity_topk_50k", "splatfacto_big")
DISPLAY = ("Baseline", "Poda 100k", "Poda 50k", "Splatfacto-big")
PCVR_NAMES = ("baseline", "pruned100k", "pruned50k", "splatfacto_big")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def quest_rows() -> list[dict]:
    old = read_json(DERIVED / "quest_full_pose_performance_with_50k_memory_v01" / "summary.json")
    by_name = {item["representation"]: item for item in old["summaries"]}
    if set(by_name) != set(LABELS[:3]) or any(item["repetitions"] != 5 for item in by_name.values()):
        raise ValueError("Série nativa baseline/100k/50k incompleta")
    big = read_json(DERIVED / "quest_splatfacto_big_current_build_five_run_v01" / "summary.json")
    if big["run_count"] != 5 or [item["run_id"] for item in big["runs"]] != [
        f"quest_fullpose_perf_v01_splatfacto_big_r{index:02d}" for index in range(2, 7)
    ]:
        raise ValueError("Série nativa splatfacto-big atual incompleta")
    rows = []
    for label in LABELS[:3]:
        source = by_name[label]
        interval = source["application_mean_of_run_means_ms"]
        rows.append({
            "representation": label,
            "runs": 5,
            "application_mean_ms": interval,
            "application_run_mean_sd_ms": "",
            "application_mean_p95_ms": source["application_mean_of_run_p95_ms"],
            "derived_application_fps": 1000.0 / interval,
            "ovr_csv_average_fps": source["ovr_mean_average_frame_rate"],
            "ovr_app_gpu_time_ms": source["ovr_mean_app_gpu_time_ms"],
            "ovr_stale_frame_count": source["ovr_mean_stale_frame_count"],
        })
    interval = big["application_mean_of_run_means_ms"]
    rows.append({
        "representation": "splatfacto_big",
        "runs": 5,
        "application_mean_ms": interval,
        "application_run_mean_sd_ms": big["application_sample_sd_of_run_means_ms"],
        "application_mean_p95_ms": fmean(item["application_p95_ms"] for item in big["runs"]),
        "derived_application_fps": 1000.0 / interval,
        "ovr_csv_average_fps": fmean(item["ovr_csv_average_frame_rate_all_rows"] for item in big["runs"]),
        "ovr_app_gpu_time_ms": "",
        "ovr_stale_frame_count": "",
    })
    return rows


def pcvr_rows() -> list[dict]:
    manifest = read_json(EXPERIMENT / "pcvr_windows_59159_no_ovr_reset_series_v01.json")
    validation = read_json(DERIVED / "pcvr_windows_59159_no_ovr_reset_validation_v01" / "validation.json")
    if not validation["all_runs_valid"] or len(validation["runs"]) != 20:
        raise ValueError("A validação PCVR não contém 20 runs válidas")
    with (DERIVED / "pcvr_windows_59159_no_ovr_reset_analysis_v01" / "per_run_summary.csv").open(
        newline="", encoding="utf-8-sig"
    ) as stream:
        all_rows = list(csv.DictReader(stream))
    if len(all_rows) != 20:
        raise ValueError("A análise PCVR não contém 20 linhas")
    by_name: dict[str, list[dict]] = defaultdict(list)
    for row in all_rows:
        by_name[row["variant"]].append(row)
    rows = []
    for label, pcvr_name in zip(LABELS, PCVR_NAMES):
        items = by_name[pcvr_name]
        expected_ids = manifest["runs_by_variant"][pcvr_name]
        if len(items) != 5 or [item["run_id"] for item in items] != expected_ids:
            raise ValueError(f"IDs PCVR inconsistentes: {pcvr_name}")
        def values(key: str) -> list[float]:
            return [float(item[key]) for item in items]
        intervals = values("app_interval_mean_ms")
        mean_ms = fmean(intervals)
        rows.append({
            "representation": label,
            "runs": 5,
            "application_mean_ms": mean_ms,
            "application_run_mean_sd_ms": stdev(intervals),
            "application_mean_p95_ms": fmean(values("app_interval_p95_ms")),
            "derived_application_fps": 1000.0 / mean_ms,
            "fraction_frames_within_72hz_budget": fmean(values("fraction_app_frames_within_72hz_budget")),
            "unity_gpu_time_ms": fmean(values("unity_gpu_frame_mean_ms")),
            "windows_working_set_mb": fmean(values("windows_working_set_mean_mb")),
            "windows_gpu_dedicated_usage_mb": fmean(values("windows_gpu_dedicated_usage_mean_mb")),
        })
    return rows


def comparison_rows(quest: list[dict], pcvr: list[dict]) -> list[dict]:
    rows = []
    for native, desktop in zip(quest, pcvr):
        if native["representation"] != desktop["representation"]:
            raise ValueError("Ordem de representações divergente")
        n_ms, p_ms = native["application_mean_ms"], desktop["application_mean_ms"]
        rows.append({
            "representation": native["representation"],
            "quest_native_mean_ms": n_ms,
            "pcvr_windows_mean_ms": p_ms,
            "descriptive_interval_reduction_percent": 100.0 * (1.0 - p_ms / n_ms),
            "quest_native_derived_fps": 1000.0 / n_ms,
            "pcvr_windows_derived_fps": 1000.0 / p_ms,
        })
    return rows


def chart_svg(path: Path, title: str, unit: str, native: list[float], pcvr: list[float],
              maximum: float, ticks: tuple[int, ...]) -> None:
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="560" viewBox="0 0 1000 560">',
        '<rect width="1000" height="560" fill="white"/>',
        '<style>text{font-family:DejaVu Sans,sans-serif;fill:#222}</style>',
        f'<text x="500" y="32" text-anchor="middle" font-size="21">{html.escape(title)}</text>',
    ]
    for tick in ticks:
        y = 415 - tick / maximum * 315
        lines.extend([
            f'<path d="M85 {y:.2f} H960" stroke="#ddd"/>',
            f'<text x="72" y="{y+5:.2f}" text-anchor="end" font-size="16">{tick}</text>',
        ])
    for index, label in enumerate(DISPLAY):
        center = 190 + index * 220
        for offset, value, color in ((-58, native[index], "#356fa3"), (4, pcvr[index], "#b56528")):
            height = value / maximum * 315
            lines.extend([
                f'<rect x="{center+offset}" y="{415-height:.2f}" width="54" height="{height:.2f}" fill="{color}"/>',
                f'<text x="{center+offset+27}" y="{405-height:.2f}" text-anchor="middle" font-size="16">{value:.2f}</text>',
            ])
        lines.append(f'<text x="{center}" y="445" text-anchor="middle" font-size="16">{html.escape(label)}</text>')
    lines.extend([
        f'<text transform="translate(24 260) rotate(-90)" text-anchor="middle" font-size="17">{html.escape(unit)}</text>',
        '<rect x="250" y="475" width="20" height="20" fill="#356fa3"/>',
        '<text x="280" y="492" font-size="16">Quest nativo</text>',
        '<rect x="540" y="475" width="20" height="20" fill="#b56528"/>',
        '<text x="570" y="492" font-size="16">PCVR / Horizon Link</text>',
        '<text x="500" y="535" text-anchor="middle" font-size="14">Médias de cinco execuções por representação em cada rota.</text>',
        '</svg>',
    ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Saída já existe; não será sobrescrita: {OUTPUT}")
    representations = representation_rows()
    quest = quest_rows()
    pcvr = pcvr_rows()
    comparison = comparison_rows(quest, pcvr)
    OUTPUT.mkdir(parents=True)
    write_csv(OUTPUT / "representation_quality.csv", representations)
    write_csv(OUTPUT / "quest_performance.csv", quest)
    write_csv(OUTPUT / "pcvr_performance.csv", pcvr)
    write_csv(OUTPUT / "platform_comparison.csv", comparison)
    write_csv(OUTPUT / "qualitative_observations.csv", qualitative_rows())
    summary = {
        "schema_version": "1.0",
        "record_type": "derived_results_consolidation_current_five_run_series",
        "scene_id": "ns_poster",
        "native_run_count_per_representation": 5,
        "pcvr_run_count_per_representation": 5,
        "representations": representations,
        "quest_performance": quest,
        "pcvr_performance": pcvr,
        "platform_comparison": comparison,
        "historical_splatfacto_big_run_excluded_from_primary_series": "quest_visual_v04_splatfacto_big_fullpose_r01",
        "limits": [
            "PCVR é contingência renderizada no computador, não execução Android standalone.",
            "FPS derivado de intervalos da aplicação não mede quadros apresentados ao visor.",
            "As cinco runs splatfacto-big atuais ocorreram próximas no tempo.",
            "As órbitas de 144 poses são diagnósticos visuais instrumentados, não sessões de movimento livre.",
        ],
    }
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    FIGURES.mkdir(parents=True, exist_ok=True)
    charts = (
        ("quest_pcvr_frame_time_v02", "Intervalo médio entre quadros da aplicação", "Tempo (ms)",
         [item["application_mean_ms"] for item in quest], [item["application_mean_ms"] for item in pcvr],
         75, (0, 15, 30, 45, 60, 75)),
        ("quest_pcvr_frame_rate_v02", "Taxa derivada do intervalo médio entre quadros", "Taxa estimada (quadros/s)",
         [item["derived_application_fps"] for item in quest],
         [item["derived_application_fps"] for item in pcvr], 90, (0, 15, 30, 45, 60, 75, 90)),
    )
    for name, title, unit, native, desktop, maximum, ticks in charts:
        source = OUTPUT / f"{name}.svg"
        chart_svg(source, title, unit, native, desktop, maximum, ticks)
        subprocess.run(["rsvg-convert", "--width", "2000", "--output", str(FIGURES / f"{name}.png"),
                        str(source)], check=True)
    print(f"CURRENT_RESULTS_CONSOLIDATION_OK: {OUTPUT}")


if __name__ == "__main__":
    main()
