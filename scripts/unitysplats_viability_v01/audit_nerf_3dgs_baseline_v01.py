#!/usr/bin/env python3
"""Audit retained Nerfacto/Splatfacto baseline evidence without modifying it."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import struct
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
BASELINE = REPO / "experiments/baseline_v01/exp_ns_poster_baseline_v01"
OFFLINE = REPO / "experiments/results/ns_poster_v01/offline/baseline_evaluation"
DEFAULT_OUTPUT = (
    REPO / "experiments/unitysplats_viability_v01/derived/nerf_3dgs_baseline_audit_v01/audit.json"
)
METHODS = ("nerfacto", "splatfacto")
COMMON_FLAGS = ("--data", "--eval-mode", "--downscale-factor", "--machine.seed", "--max-num-iterations")


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def png_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"Invalid PNG header: {path}")
    return struct.unpack(">II", header[16:24])


def model_camera_optimizer_mode(path: Path) -> str:
    config = path.read_text(encoding="utf-8")
    model_part = config.split("  model: !!python/object:", 1)
    if len(model_part) != 2:
        raise ValueError(f"Model config not found: {path}")
    match = re.search(r"(?m)^    camera_optimizer:.*\n(?:^      .*\n)*?^      mode: (.+)$", model_part[1])
    if not match:
        raise ValueError(f"Camera optimizer mode not found: {path}")
    return match.group(1).strip().strip("'\"")


def train_flags(command: str) -> dict[str, str]:
    words = shlex.split(command)
    return {flag: words[words.index(flag) + 1] for flag in COMMON_FLAGS}


def audit_method(method: str) -> dict:
    stage_path = BASELINE / "stages" / f"train_{method}.json"
    config_path = REPO / "experiments/baseline_v01" / f"baseline_v01_{method}_config.yml"
    metrics_path = OFFLINE / method / "baseline_v01/metrics.json"
    renders_dir = metrics_path.parent / "renders"
    stage = json.loads(stage_path.read_text(encoding="utf-8"))
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    if metrics["method_name"] != method:
        raise ValueError(f"Unexpected method in {metrics_path}")
    files = sorted(renders_dir.glob("eval_img_*.png"))
    indices = [path.stem.removeprefix("eval_img_") for path in files]
    if indices != [f"{number:04d}" for number in range(13)]:
        raise ValueError(f"Missing or unexpected test indices for {method}: {indices}")
    dimensions = {f"{width}x{height}" for width, height in map(png_dimensions, files)}
    if len(dimensions) != 1:
        raise ValueError(f"Variable image dimensions within {method}: {dimensions}")
    width, height = png_dimensions(files[0])
    if width % 2:
        raise ValueError(f"Combined evaluation image has odd width: {files[0]}")
    return {
        "training_flags": train_flags(stage["command"]),
        "training_duration_seconds": stage["duration_seconds"],
        "camera_optimizer_mode": model_camera_optimizer_mode(config_path),
        "metrics": {name: metrics["results"][name] for name in ("psnr", "ssim", "lpips")},
        "test_indices": indices,
        "test_image_count": len(files),
        "evaluation_pair_dimensions": [width, height],
        "evaluation_pair_half_dimensions": [width // 2, height],
        "sha256": {
            "train_stage": digest(stage_path),
            "config": digest(config_path),
            "metrics": digest(metrics_path),
            "evaluation_pairs": {path.name: digest(path) for path in files},
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Audit output already exists: {args.output}")
    models = {method: audit_method(method) for method in METHODS}
    left, right = (models[method] for method in METHODS)
    shared_flags = {
        flag: left["training_flags"][flag] == right["training_flags"][flag]
        for flag in COMMON_FLAGS
    }
    same_indices = left["test_indices"] == right["test_indices"]
    if not all(shared_flags.values()) or not same_indices:
        raise ValueError(f"Baseline inputs or test indices differ: {shared_flags}, {same_indices}")
    record = {
        "schema_version": "1.0",
        "record_type": "nerfacto_splatfacto_baseline_evidence_audit",
        "scene_id": "ns_poster",
        "experiment_id": "exp_ns_poster_baseline_v01",
        "shared_training_flags": shared_flags,
        "matching_test_indices": same_indices,
        "models": models,
        "strict_photometric_comparison_ready": (
            left["evaluation_pair_half_dimensions"] == right["evaluation_pair_half_dimensions"]
            and left["camera_optimizer_mode"] == right["camera_optimizer_mode"]
        ),
        "limitations": [
            "Matching eval_img indices do not alone prove identical camera poses, intrinsics or reference pixels.",
            "The PNG pairs have different pixel dimensions; no quality metric was recomputed by this audit.",
            "Camera optimizer modes differ; evaluation camera behavior must be checked in the Colab runtime.",
            "Nerfacto was not run on the Quest; offline FPS is not on-device FPS.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Audit saved: {args.output}")
    print(f"Strict photometric comparison ready: {record['strict_photometric_comparison_ready']}")


if __name__ == "__main__":
    main()
