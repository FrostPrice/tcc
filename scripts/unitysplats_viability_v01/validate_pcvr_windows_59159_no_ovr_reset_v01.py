#!/usr/bin/env python3
"""Validate the planned 5x4 Windows/Link series and derive run-level summaries.

Requires Python 3.11+ and Pillow. Never changes raw evidence and refuses to
overwrite an existing derived report directory.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from statistics import fmean, stdev

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/unitysplats_viability_v01"
EVIDENCE = EXPERIMENT / "evidence"
MANIFEST = EXPERIMENT / "pcvr_windows_59159_no_ovr_reset_series_v01.json"
OUTPUT = EXPERIMENT / "derived/pcvr_windows_59159_no_ovr_reset_validation_v01"
FRAME_BUDGET_MS = 1000.0 / 72.0

SPECS = {
    "baseline": (
        "spark_baseline_visual_full_pose_v01", "baseline_v01",
        "desktop_horizon_link_baseline_visual_full_pose_v01", 195760,
        "experiments/baseline_v01/exp_ns_poster_baseline_v01_baseline_v01.ply",
        "23e3b3d3cd47e1aa0ad1daf7df96c4bd620af9edaf7996ccb865f5b60b80bebb",
    ),
    "pruned100k": (
        "spark_opacity_topk_100k_visual_full_pose_v01", "opacity_topk_100k_v01",
        "desktop_horizon_link_opacity_topk_100k_visual_full_pose_v01", 100000,
        "experiments/pruning_v01/exp_ns_poster_opacity_topk_100k_v01.ply",
        "b2af0f8f9bda2ab2cc54db3e34147b6e02ea73cd71eb682ae803739f4f34c1d3",
    ),
    "pruned50k": (
        "spark_opacity_topk_50k_visual_full_pose_v01", "opacity_topk_50k_v01",
        "desktop_horizon_link_opacity_topk_50k_visual_full_pose_v01", 50000,
        "experiments/pruning_50k_v01/exp_ns_poster_opacity_topk_50k_v01.ply",
        "f4a5a1f80cd2d448338c22b2b21a777e2151f0171ad42dfd74046623742b26e5",
    ),
    "splatfacto_big": (
        "spark_splatfacto_big_visual_full_pose_v01", "splatfacto_big_v01",
        "desktop_horizon_link_splatfacto_big_visual_full_pose_v01", 470962,
        "experiments/colab/exports/exp_ns_poster_splatfacto_big_v01/splatfacto/"
        "splatfacto_big_v01/gaussian_splat/"
        "exp_ns_poster_splatfacto_big_v01_splatfacto_big_v01.ply",
        "70716105acdaa18caa3523b52c69cd8d46ab96650bbf4c6ad42a17868a651505",
    ),
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def check(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def indexed_file(directory: Path, index_name: str, expected_suffix: str, subdirectory: str) -> Path:
    names = [x.strip() for x in (directory / index_name).read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    paths = [directory / subdirectory / x for x in names if x.endswith(expected_suffix)]
    if len(paths) != 1 or not paths[0].is_file():
        raise ValueError(f"{index_name}: expected one new {expected_suffix} file")
    return paths[0]


def inspect_run(variant: str, run_id: str, manifest: dict, ply_hash: str) -> dict:
    spec = SPECS[variant]
    app_id, representation_id, build_id, gaussian_count, _, expected_ply_hash = spec
    directory = EVIDENCE / run_id
    errors: list[str] = []
    warnings: list[str] = []
    row = {"run_id": run_id, "variant": variant, "gaussian_count": gaussian_count}
    if not directory.is_dir():
        return {**row, "status": "invalid", "errors": ["evidence directory missing"], "warnings": []}

    try:
        metadata = read_json(directory / "run_metadata.json")
        build = read_json(directory / "build_record.json")
        ovr = read_json(directory / "ovr_state.json")
        process = read_json(directory / "process_metrics.json")
        app_file = indexed_file(directory, "app_measurements_new.txt", ".json", "app_measurements")
        app = read_json(app_file)
        visual_names = [x.strip() for x in (directory / "visual_evaluation_new.txt").read_text(encoding="utf-8-sig").splitlines() if x.strip()]
        visual_json = [read_json(directory / "visual_evaluation" / name) for name in visual_names if name.endswith(".json")]
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {**row, "status": "invalid", "errors": [f"required evidence unreadable: {exc}"], "warnings": []}

    check(metadata.get("run_id") == run_id, "run ID mismatch", errors)
    check(metadata.get("execution_scope") == "desktop_streaming_diagnostic", "scope mismatch", errors)
    check(metadata.get("condition_id") == "static_reference", "condition mismatch", errors)
    check(metadata.get("expected_variant_id") == app_id, "metadata variant mismatch", errors)
    check(metadata.get("expected_representation_variant_id") == representation_id, "metadata representation mismatch", errors)
    check(metadata.get("expected_alignment_mode") == "FullPoseOnce", "metadata pose mode mismatch", errors)
    check(metadata.get("external_capture_seconds") == 75, "host capture duration configuration mismatch", errors)
    check(metadata.get("screenshot_sequence_count") == 5, "screenshot count configuration mismatch", errors)
    check(metadata.get("screenshot_sequence_initial_delay_seconds") == 30, "screenshot delay mismatch", errors)
    check(metadata.get("screenshot_sequence_interval_seconds") == 5, "screenshot interval mismatch", errors)
    check(build.get("variantId") == build_id, "build variant mismatch", errors)
    check(build.get("buildTarget") == "StandaloneWindows64", "build target mismatch", errors)
    check(build.get("graphicsApi") == "Direct3D12", "graphics API mismatch", errors)
    check(build.get("scriptingBackend") == "IL2CPP", "scripting backend mismatch", errors)
    check(build.get("executableSha256", "").lower() == metadata.get("executable_sha256", "").lower(), "build/metadata EXE hash mismatch", errors)
    exe = Path(metadata.get("executable_path", ""))
    check(exe.is_file() and sha256(exe) == metadata.get("executable_sha256", "").lower(), "current EXE hash mismatch", errors)

    check(ovr.get("run_id") == run_id and ovr.get("variant") == variant, "OVR record ID/variant mismatch", errors)
    check(ovr.get("series_id") == manifest["series_id"], "series ID mismatch", errors)
    check(ovr.get("protocol_id") == manifest["protocol_id"], "protocol ID mismatch", errors)
    check(ovr.get("headset_link_version") == manifest["headset_link_version"], "headset Link version mismatch", errors)
    check(ovr.get("pc_link_version_operator_confirmed") == "208", "PC Link version not confirmed", errors)
    check(ovr.get("nvidia_driver_version") == "591.59", "NVIDIA driver mismatch", errors)
    check(ovr.get("ovr_reset_requested") is False, "OVR reset requested", errors)
    check(ovr.get("operator_confirmed_link_before_run") is True, "operator did not confirm Link before run", errors)
    check(ovr.get("ovr_process_unchanged_during_run") is True, "OVR process changed during run", errors)
    check(ovr.get("ovr_pid_before_run") == ovr.get("ovr_pid_after_run"), "OVR PID differs before/after", errors)
    check(ovr.get("ovr_started_at_before_run_local") == ovr.get("ovr_started_at_after_run_local"), "OVR start time differs", errors)
    nvidia_text = (directory / "nvidia-smi.txt").read_text(encoding="utf-8-sig", errors="replace")
    check("Driver Version" in nvidia_text and "591.59" in nvidia_text, "raw nvidia-smi driver record mismatch", errors)

    check(app.get("variantId") == app_id, "application variant mismatch", errors)
    check(app.get("representationVariantId") == representation_id, "application representation mismatch", errors)
    check(app.get("representationGaussianCount") == gaussian_count, "Gaussian count mismatch", errors)
    check(app.get("representationPlySha256", "").lower() == expected_ply_hash == ply_hash, "PLY hash mismatch", errors)
    check(app.get("conditionId") == "static_reference", "application condition mismatch", errors)
    check(app.get("completionReason") == "measurement_window_completed", "measurement incomplete", errors)
    check(app.get("automatedSequenceStarted") is True, "automated sequence absent", errors)
    check(app.get("referencePoseAlignmentCompleted") is True, "pose alignment incomplete", errors)
    check(app.get("referencePoseAlignmentMode") == "FullPoseOnce", "pose alignment mode mismatch", errors)
    check(app.get("platform") == "WindowsPlayer" and app.get("graphicsDeviceType") == "Direct3D12", "application platform mismatch", errors)
    check(math.isclose(float(app.get("xrDisplayRefreshRateHz", 0)), 72.0, rel_tol=0.001), "refresh rate mismatch", errors)
    check(math.isclose(float(app.get("requestedMeasurementSeconds", 0)), 30.0, abs_tol=0.01), "application measurement window mismatch", errors)
    try:
        actual_seconds = (timestamp(app["finishedAtUtc"]) - timestamp(app["measurementStartedAtUtc"])).total_seconds()
        check(29.0 <= actual_seconds <= 31.5, "application measurement timestamp span mismatch", errors)
        host_start, host_finish = timestamp(metadata["host_capture_started_at_utc"]), timestamp(metadata["host_capture_finished_at_utc"])
        check(70.0 <= (host_finish - host_start).total_seconds() <= 100.0, "host capture timestamp span unusual", errors)
        check(host_start <= timestamp(app["measurementStartedAtUtc"]) <= timestamp(app["finishedAtUtc"]) <= host_finish, "application window outside host capture", errors)
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f"invalid capture timestamps: {exc}")

    interval = app.get("applicationFrameIntervalMs", [])
    cpu = app.get("unityCpuFrameTimeMs", [])
    gpu = app.get("unityGpuFrameTimeMs", [])
    for key, values, summary_key in (
        ("application interval", interval, "applicationFrameInterval"),
        ("Unity CPU", cpu, "unityCpuFrameTime"),
        ("Unity GPU", gpu, "unityGpuFrameTime"),
    ):
        check(len(values) > 100 and all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in values), f"{key} vector invalid", errors)
        summary = app.get(summary_key, {})
        check(summary.get("sampleCount") == len(values), f"{key} sample count mismatch", errors)
        if values:
            check(math.isclose(fmean(values), float(summary.get("meanMs", 0)), rel_tol=1e-5), f"{key} mean mismatch", errors)
    if interval:
        row.update(
            app_interval_mean_ms=fmean(interval),
            app_interval_p95_ms=float(app["applicationFrameInterval"]["p95Ms"]),
            estimated_hz_from_app_interval=1000.0 / fmean(interval),
            app_frame_samples=len(interval),
            frame_fraction_within_72hz_budget=sum(x <= FRAME_BUDGET_MS for x in interval) / len(interval),
            unity_gpu_mean_ms=fmean(gpu) if gpu else None,
        )

    check(len(visual_json) == 2, "expected reference capture and XR marker", errors)
    reference = [x for x in visual_json if x.get("captureKind") == "monoscopic_reference_pose_diagnostic"]
    marker = [x for x in visual_json if x.get("captureKind") == "tracked_xr_stereo_screencap_marker"]
    check(len(reference) == 1 and len(marker) == 1, "visual record types mismatch", errors)
    if marker:
        check(marker[0].get("alignmentCompleted") is True and marker[0].get("alignmentMode") == "FullPoseOnce", "XR marker alignment mismatch", errors)
        check(marker[0].get("variantId") == app_id, "XR marker variant mismatch", errors)
    if reference:
        check(reference[0].get("variantId") == app_id, "reference capture variant mismatch", errors)
        image_name = reference[0].get("imageFile", "")
        check((directory / "visual_evaluation" / image_name).is_file(), "reference capture image missing", errors)

    check((directory / "logcat.txt").stat().st_size > 0, "empty logcat", errors)
    check((directory / "player.log").stat().st_size > 0, "empty player log", errors)
    samples = process.get("samples", [])
    gpu_samples = process.get("gpu_samples", [])
    check(any(x.get("working_set_bytes", 0) > 0 and x.get("cpu_utilization_percent_of_host") is not None for x in samples), "Windows CPU/RAM samples absent", errors)
    check(any(x.get("gpu_engines") and not x.get("gpu_counter_error") for x in gpu_samples), "Windows GPU samples absent", errors)
    row["windows_process_samples"] = len(samples)
    row["windows_gpu_samples"] = len(gpu_samples)

    validation = (directory / "validation_status.txt").read_text(encoding="utf-8-sig")
    shutdown = (directory / "player_shutdown_status.txt").read_text(encoding="utf-8-sig")
    operator = (directory / "operator_visual_status.txt").read_text(encoding="utf-8-sig")
    check(validation.startswith("Verificações automáticas passaram"), "collector automatic validation failed", errors)
    check("encerrou após CloseMainWindow; ExitCode=0." in shutdown or "já havia terminado; ExitCode=0." in shutdown, "player did not exit normally", errors)
    check(operator.startswith("Operador confirmou cena visível e estável"), "operator visual confirmation absent", errors)
    check("Screenshot do framebuffer do Quest copiado via ADB" in (directory / "headset_screenshot_status.txt").read_text(encoding="utf-8-sig"), "ADB screenshot status mismatch", errors)

    frames = sorted((directory / "screenshot_sequence").glob("frame_*.png"))
    check(len(frames) == 5, "expected five ADB frames", errors)
    sizes: set[tuple[int, int]] = set()
    hashes: set[str] = set()
    for frame in frames + [directory / "screenshot.png"]:
        try:
            with Image.open(frame) as image:
                image.verify()
            with Image.open(frame) as image:
                sizes.add(image.size)
            if frame in frames:
                hashes.add(sha256(frame))
        except (OSError, ValueError) as exc:
            errors.append(f"PNG unreadable: {frame.name}: {exc}")
    check(len(sizes) == 1, "ADB frame dimensions differ", errors)
    if len(hashes) == 1:
        warnings.append("all five ADB frames are byte-identical; inspect streaming behavior")
    row["adb_png_count"] = len(frames)
    row["adb_png_dimensions"] = "x".join(map(str, next(iter(sizes)))) if sizes else ""
    row["adb_distinct_png_count"] = len(hashes)
    for frame in frames:
        stamp = frame.with_suffix(".utc.txt")
        try:
            when = timestamp(stamp.read_text(encoding="utf-8-sig").strip())
            check(host_start <= when <= host_finish, f"ADB frame time outside host capture: {frame.name}", errors)
        except (OSError, ValueError, UnboundLocalError) as exc:
            errors.append(f"ADB frame timestamp invalid: {frame.name}: {exc}")

    row.update(status="valid_technical_and_operator", errors=errors, warnings=warnings)
    if errors:
        row["status"] = "invalid"
    return row


def make_contact_sheet(variant: str, run_ids: list[str], output: Path) -> None:
    tile_w, tile_h, label_h = 420, 220, 25
    sheet = Image.new("RGB", (tile_w * 5, (tile_h + label_h) * 5), "#202020")
    draw = ImageDraw.Draw(sheet)
    for row, run_id in enumerate(run_ids):
        for column in range(5):
            frame = EVIDENCE / run_id / "screenshot_sequence" / f"frame_{column + 1:02}.png"
            if frame.is_file():
                with Image.open(frame) as original:
                    image = original.convert("RGB")
                    image.thumbnail((tile_w, tile_h))
                    sheet.paste(image, (column * tile_w, row * (tile_h + label_h) + label_h))
            draw.text((column * tile_w + 5, row * (tile_h + label_h) + 5),
                      f"{variant} {run_id.rsplit('_', 1)[-1]} frame {column + 1}", fill="white")
    sheet.save(output, optimize=True)


def main() -> int:
    if OUTPUT.exists():
        raise FileExistsError(f"derived output already exists: {OUTPUT}")
    manifest = read_json(MANIFEST)
    run_groups = manifest["runs_by_variant"]
    all_ids = [run_id for ids in run_groups.values() for run_id in ids]
    if len(all_ids) != 20 or len(set(all_ids)) != 20 or set(run_groups) != set(SPECS):
        raise ValueError("manifest must contain 20 unique runs across the four variants")
    for variant, ids in run_groups.items():
        if len(ids) != 5 or any(not run_id.startswith(f"desktop_horizon_link_{variant}_fullpose_r") for run_id in ids):
            raise ValueError(f"invalid five-run group: {variant}")

    ply_hashes = {variant: sha256(ROOT / spec[4]) for variant, spec in SPECS.items()}
    rows = [inspect_run(variant, run_id, manifest, ply_hashes[variant])
            for variant, ids in run_groups.items() for run_id in ids]
    OUTPUT.mkdir(parents=True)
    (OUTPUT / "validation.json").write_text(json.dumps({
        "schema_version": "1.0",
        "series_id": manifest["series_id"],
        "manifest": str(MANIFEST.relative_to(ROOT)).replace("\\", "/"),
        "manifest_sha256": sha256(MANIFEST),
        "raw_evidence_preserved": True,
        "all_runs_valid": all(row["status"] == "valid_technical_and_operator" for row in rows),
        "visual_review_limit": "Contact sheets need human inspection; ADB images cannot prove binocular comfort or native Android performance.",
        "runs": rows,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    csv_fields = ["run_id", "variant", "status", "gaussian_count", "app_frame_samples",
                  "app_interval_mean_ms", "app_interval_p95_ms", "estimated_hz_from_app_interval",
                  "frame_fraction_within_72hz_budget", "unity_gpu_mean_ms", "windows_process_samples",
                  "windows_gpu_samples", "adb_png_count", "adb_png_dimensions", "adb_distinct_png_count"]
    with (OUTPUT / "per_run_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in csv_fields} for row in rows)
    for variant, ids in run_groups.items():
        make_contact_sheet(variant, ids, OUTPUT / f"contact_sheet_{variant}.png")

    lines = ["# Validação da série PC/Link 5×4 sem reinício do OVRServer", "",
             "Métricas abaixo são do player Unity no PC Windows; Hz é estimado a partir do intervalo médio dos frames da aplicação. Não é FPS medido pelo display Android do Quest.", "",
             f"Runs com validação técnica e confirmação do operador: {sum(row['status'] == 'valid_technical_and_operator' for row in rows)}/20.", "",
             "| Variante | n | Splats | Intervalo médio por run (ms), média ± DP | Faixa de Hz estimados | p95 por run (ms), faixa |",
             "|---|---:|---:|---:|---:|---:|"]
    for variant, ids in run_groups.items():
        subset = [row for row in rows if row["variant"] == variant and row["status"] == "valid_technical_and_operator"]
        if not subset:
            lines.append(f"| {variant} | 0 | {SPECS[variant][3]} | — | — | — |")
            continue
        means = [row["app_interval_mean_ms"] for row in subset]
        hz = [row["estimated_hz_from_app_interval"] for row in subset]
        p95 = [row["app_interval_p95_ms"] for row in subset]
        lines.append(f"| {variant} | {len(subset)} | {SPECS[variant][3]} | {fmean(means):.3f} ± {stdev(means) if len(means) > 1 else 0:.3f} | {min(hz):.2f}–{max(hz):.2f} | {min(p95):.3f}–{max(p95):.3f} |")
    lines += ["", "## Limites", "",
              "- Cada run contém uma janela de medição Unity de 30 s dentro da coleta externa de 75 s. Os frames de uma run não são réplicas independentes.",
              "- ADB mostra o framebuffer transmitido ao Quest. As imagens não medem FPS, latência, VRAM ou conforto do headset.",
              "- Memória e GPU em `process_metrics.json` pertencem ao processo Windows do player, não ao Quest.",
              "- O descompasso Link v207/v208 permanece; a estabilidade observada não estabelece sua causa.",
              "- A inspeção visual das folhas de contato complementa a validação de arquivo e a confirmação do operador.", ""]
    (OUTPUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Validated {sum(row['status'] == 'valid_technical_and_operator' for row in rows)}/20: {OUTPUT}")
    for row in rows:
        for error in row["errors"]:
            print(f"ERROR {row['run_id']}: {error}", file=sys.stderr)
        for warning in row["warnings"]:
            print(f"WARNING {row['run_id']}: {warning}", file=sys.stderr)
    return 0 if all(row["status"] == "valid_technical_and_operator" for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
