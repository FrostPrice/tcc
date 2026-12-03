#!/usr/bin/env python3
"""Validate and summarize five static native Quest splatfacto-big runs."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from statistics import fmean, stdev


EXPERIMENT = Path(__file__).resolve().parents[2] / "experiments/unitysplats_viability_v01"
EVIDENCE = EXPERIMENT / "evidence"
OUTPUT = EXPERIMENT / "derived" / "quest_splatfacto_big_five_run_v01"
RUN_IDS = ["quest_visual_v04_splatfacto_big_fullpose_r01"] + [
    f"quest_fullpose_perf_v01_splatfacto_big_r{index:02d}" for index in range(2, 6)
]
EXPECTED_APK_SHA256 = "012c742f37b65fbf3219e5c037ecdad971cc73bd5c11a81e1ba53277dbf098aa"
EXPECTED_PLY_SHA256 = "70716105acdaa18caa3523b52c69cd8d46ab96650bbf4c6ad42a17868a651505"
EXPECTED_VARIANT = "spark_splatfacto_big_visual_full_pose_v01"
EXPECTED_REPRESENTATION = "splatfacto_big_v01"


def one_file(directory: Path, pattern: str) -> Path:
    matches = sorted(directory.glob(pattern))
    if len(matches) != 1:
        raise ValueError(f"Esperado exatamente um {pattern} em {directory}; encontrados {len(matches)}")
    return matches[0]


def require(value: bool, message: str) -> None:
    if not value:
        raise ValueError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_run(run_id: str) -> dict:
    folder = EVIDENCE / run_id
    metadata = json.loads((folder / "run_metadata.json").read_text(encoding="utf-8"))
    report_path = one_file(folder / "app_measurements", "*.json")
    marker_path = one_file(folder / "visual_evaluation", "tracked_pose_*.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    marker = json.loads(marker_path.read_text(encoding="utf-8"))

    require(metadata["run_id"] == run_id, f"ID de metadados incorreto: {run_id}")
    require(metadata["condition_id"] == "static_reference", f"Condição incorreta: {run_id}")
    require(metadata["apk_sha256"] == EXPECTED_APK_SHA256, f"APK diferente: {run_id}")
    require(report["variantId"] == marker["variantId"] == EXPECTED_VARIANT,
            f"Variante diferente: {run_id}")
    require(report["representationVariantId"] == marker["representationVariantId"] == EXPECTED_REPRESENTATION,
            f"Representação diferente: {run_id}")
    require(report["representationPlySha256"] == EXPECTED_PLY_SHA256,
            f"PLY diferente: {run_id}")
    require(report["representationGaussianCount"] == 470962, f"Contagem diferente: {run_id}")
    require(report["representationImportCompression"] == "Spark", f"Compressão diferente: {run_id}")
    require(report["platform"] == "Android" and report["deviceModel"] == "Oculus Quest 3S",
            f"Dispositivo diferente: {run_id}")
    require(report["conditionId"] == "static_reference", f"Condição do aplicativo diferente: {run_id}")
    require(report["automatedSequenceStarted"] is True and
            report["completionReason"] == "measurement_window_completed", f"Janela incompleta: {run_id}")
    require(report["warmupFrames"] == 180 and report["requestedMeasurementSeconds"] == 30.0,
            f"Protocolo temporal diferente: {run_id}")
    require(report["referencePoseAlignmentMode"] == marker["alignmentMode"] == "FullPoseOnce" and
            report["referencePoseAlignmentCompleted"] is True and marker["alignmentCompleted"] is True,
            f"Alinhamento incompleto: {run_id}")
    renderer = {
        "rendererGammaToLinear": True, "rendererShDegree": 3, "rendererBrightness": 1.0,
        "rendererSplatDownscaleFactor": 0.0, "rendererAsyncUpload": False,
        "rendererSortMode": "Always", "rendererSortRefreshRate": 1,
        "rendererCutoutsRefreshRate": 1, "rendererRenderOrder": 0,
    }
    require(all(report[key] == value for key, value in renderer.items()), f"Renderer diferente: {run_id}")

    interval = report["applicationFrameInterval"]
    require(interval["sampleCount"] == len(report["applicationFrameIntervalMs"]) > 0,
            f"Amostras de quadro inconsistentes: {run_id}")
    require(71.9 <= report["xrDisplayRefreshRateHz"] <= 72.1,
            f"Refresh configurado diferente: {run_id}")
    csv_names = [name.strip() for name in (folder / "ovr_metrics_new.txt").read_text().splitlines()
                 if name.strip()]
    require(len(csv_names) == 1, f"CSV OVR novo não é único: {run_id}")
    csv_path = folder / "ovr_metrics" / csv_names[0]
    with csv_path.open(newline="", encoding="utf-8-sig") as stream:
        ovr_rows = list(csv.DictReader(stream))
    require(bool(ovr_rows), f"CSV OVR vazio: {run_id}")
    screenshot = folder / "screenshot.png"
    with screenshot.open("rb") as stream:
        require(stream.read(8) == b"\x89PNG\r\n\x1a\n",
                f"Screenshot PNG inválido: {run_id}")

    return {
        "run_id": run_id,
        "measurement_started_at_utc": report["measurementStartedAtUtc"],
        "quest_os_build": report["operatingSystem"],
        "apk_sha256": metadata["apk_sha256"],
        "app_report_sha256": sha256(report_path),
        "ovr_csv_sha256": sha256(csv_path),
        "sample_count": interval["sampleCount"],
        "application_mean_ms": interval["meanMs"],
        "application_p95_ms": interval["p95Ms"],
        "application_maximum_ms": interval["maximumMs"],
        "derived_application_fps": 1000.0 / interval["meanMs"],
        "ovr_csv_row_count": len(ovr_rows),
        "ovr_csv_average_frame_rate_all_rows": fmean(float(row["average_frame_rate"]) for row in ovr_rows),
        "marker_position_error_unity_units": marker["positionErrorUnityUnits"],
        "marker_rotation_error_degrees": marker["rotationErrorDegrees"],
    }


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Saída já existe; não será sobrescrita: {OUTPUT}")
    runs = [load_run(run_id) for run_id in RUN_IDS]
    means = [item["application_mean_ms"] for item in runs]
    summary = {
        "schema_version": "1.0",
        "record_type": "quest_splatfacto_big_five_run_static_analysis",
        "scene_id": "ns_poster",
        "representation_variant_id": EXPECTED_REPRESENTATION,
        "condition_id": "static_reference",
        "run_count": len(runs),
        "application_mean_of_run_means_ms": fmean(means),
        "application_sample_sd_of_run_means_ms": stdev(means),
        "derived_fps_from_mean_interval": 1000.0 / fmean(means),
        "runs": runs,
        "limitations": [
            "A primeira run foi coletada em setembro; as quatro demais, em outubro.",
            "O build do sistema do Quest difere entre a primeira run e as demais.",
            "As quatro runs novas foram coletadas em sequência próxima; não são amostras independentes de estados térmicos variados.",
            "O FPS derivado do intervalo Unity não mede FPS entregue no display do headset.",
            "A média OVR usa todas as linhas de cada CSV, que não coincidem exatamente com a janela interna de 30 s.",
        ],
    }
    OUTPUT.mkdir(parents=True)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    with (OUTPUT / "per_run.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(runs[0]))
        writer.writeheader()
        writer.writerows(runs)
    print(f"QUEST_SPLATFACTO_BIG_FIVE_RUN_ANALYSIS_OK: {OUTPUT}")


if __name__ == "__main__":
    main()
