#!/usr/bin/env python3
"""Summarize five independent Windows/Link runs per variant from validated raw evidence."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import fmean, stdev


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "experiments/unitysplats_viability_v01"
VALIDATION = BASE / "derived/pcvr_windows_59159_no_ovr_reset_validation_v01/validation.json"
EVIDENCE = BASE / "evidence"
OUTPUT = BASE / "derived/pcvr_windows_59159_no_ovr_reset_analysis_v01"
ORDER = ["baseline", "pruned100k", "pruned50k", "splatfacto_big"]


def mean_or_none(values: list[float]) -> float | None:
    return fmean(values) if values else None


def mb(value: int | float) -> float:
    return float(value) / (1024 * 1024)


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Output already exists: {OUTPUT}")
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    rows = validation["runs"]
    if not validation["all_runs_valid"] or len(rows) != 20:
        raise ValueError("Twenty valid runs are required before analysis")

    derived = []
    for row in rows:
        source = json.loads((EVIDENCE / row["run_id"] / "process_metrics.json").read_text(encoding="utf-8"))
        cpu = [sample for sample in source["samples"] if sample.get("working_set_bytes") is not None
               and sample.get("private_memory_bytes") is not None]
        gpu = [sample for sample in source["gpu_samples"] if sample.get("gpu_dedicated_usage_bytes") is not None
               and sample.get("gpu_engines") and not sample.get("gpu_counter_error")]
        if not cpu or not gpu:
            raise ValueError(f"Missing Windows process memory samples: {row['run_id']}")
        derived.append({
            "run_id": row["run_id"],
            "variant": row["variant"],
            "app_interval_mean_ms": row["app_interval_mean_ms"],
            "app_interval_p95_ms": row["app_interval_p95_ms"],
            "estimated_hz_from_app_interval": row["estimated_hz_from_app_interval"],
            "fraction_app_frames_within_72hz_budget": row["frame_fraction_within_72hz_budget"],
            "unity_gpu_frame_mean_ms": row["unity_gpu_mean_ms"],
            "windows_working_set_mean_mb": fmean(mb(x["working_set_bytes"]) for x in cpu),
            "windows_private_memory_mean_mb": fmean(mb(x["private_memory_bytes"]) for x in cpu),
            "windows_gpu_dedicated_usage_mean_mb": fmean(mb(x["gpu_dedicated_usage_bytes"]) for x in gpu),
            "windows_cpu_sample_count": len(cpu),
            "windows_gpu_sample_count": len(gpu),
        })

    OUTPUT.mkdir(parents=True)
    with (OUTPUT / "per_run_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(derived[0]))
        writer.writeheader()
        writer.writerows(derived)

    lines = [
        "# Análise descritiva PC/Link 5×4 sem reiniciar OVRServer", "",
        "Fonte: [validação de 20 runs](../pcvr_windows_59159_no_ovr_reset_validation_v01/validation.json) e arquivos brutos `process_metrics.json` de cada pasta. Cada run é uma repetição; frames e amostras de processo dentro dela não são repetições independentes.", "",
        "| Variante | n | Intervalo médio da aplicação (ms), média ± DP | Hz estimados pelo intervalo, faixa | p95 do intervalo (ms), faixa | Frames ≤ 13,889 ms, média | GPU Unity (ms), média | RAM Windows do player (MiB), média | GPU dedicada Windows do player (MiB), média |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant in ORDER:
        subset = [row for row in derived if row["variant"] == variant]
        if len(subset) != 5:
            raise ValueError(f"Expected five runs for {variant}")
        intervals = [row["app_interval_mean_ms"] for row in subset]
        hz = [row["estimated_hz_from_app_interval"] for row in subset]
        p95 = [row["app_interval_p95_ms"] for row in subset]
        within = [row["fraction_app_frames_within_72hz_budget"] for row in subset]
        lines.append(
            f"| {variant} | 5 | {fmean(intervals):.3f} ± {stdev(intervals):.3f} | "
            f"{min(hz):.2f}–{max(hz):.2f} | {min(p95):.3f}–{max(p95):.3f} | "
            f"{100*fmean(within):.1f}% | {fmean(x['unity_gpu_frame_mean_ms'] for x in subset):.2f} | "
            f"{fmean(x['windows_working_set_mean_mb'] for x in subset):.0f} | "
            f"{fmean(x['windows_gpu_dedicated_usage_mean_mb'] for x in subset):.0f} |"
        )
    lines += [
        "", "## Leitura dos resultados", "",
        "- A 50k se aproxima de 72 Hz pelo intervalo **médio** da aplicação, mas o p95 de cada run excede 13,889 ms e cerca de metade dos frames fica dentro desse orçamento. Portanto, as métricas não demonstram 72 FPS sustentados no headset.",
        "- A 100k reduz o intervalo médio em relação à baseline; a 50k reduz mais, acompanhada por degradação visual mais evidente nas capturas. `splatfacto-big` apresenta o maior intervalo médio desta série.",
        "- As medidas Unity e os contadores de RAM/GPU desta tabela pertencem ao **player Windows**. `windows_gpu_dedicated_usage_mean_mb` é memória dedicada do processo Windows, não VRAM do Quest.",
        "- O headset exibiu a cena segundo os PNGs ADB e as confirmações do operador; estes dados não medem taxa de atualização entregue, latência, dropped frames do compositor ou conforto binocular.",
        "- A série foi feita com driver NVIDIA 591.59 e Link v207 no headset/v208 no PC. Sua estabilidade observada não prova qual alteração corrigiu os travamentos anteriores.", "",
    ]
    (OUTPUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    (OUTPUT / "provenance.json").write_text(json.dumps({
        "schema_version": "1.0",
        "series_id": validation["series_id"],
        "source_validation": str(VALIDATION.relative_to(ROOT)).replace("\\", "/"),
        "run_ids": [row["run_id"] for row in rows],
        "unit_of_replication": "independent_run",
        "platform_scope": "desktop_streaming_diagnostic",
        "memory_counter_source": "Windows process working set and GPU Process Memory counter, filtered by Unity player PID",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Analyzed {len(rows)} runs: {OUTPUT}")


if __name__ == "__main__":
    main()
