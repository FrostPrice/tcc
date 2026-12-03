#!/usr/bin/env python3
"""Evaluate Nerfacto and Splatfacto on one held-out camera/reference per view.

Run inside the Nerfstudio Colab environment used for training. This does not
retrain or alter either checkpoint, and never overwrites an existing output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean, stdev

import torch
import torchvision.utils as vutils
from nerfstudio.utils.eval_utils import eval_setup
from torchmetrics.functional.image import peak_signal_noise_ratio, structural_similarity_index_measure
from torchmetrics.image.lpip import LearnedPerceptualImagePatchSimilarity


def sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def test_filenames(pipeline) -> list[Path]:
    return list(pipeline.datamanager.eval_dataset._dataparser_outputs.image_filenames)


def verify_shared_geometry(nerfacto, splatfacto) -> list[str]:
    filenames_a, filenames_b = test_filenames(nerfacto), test_filenames(splatfacto)
    names_a = [path.name for path in filenames_a]
    names_b = [path.name for path in filenames_b]
    if len(names_a) != 13 or names_a != names_b or len(set(names_a)) != 13:
        raise ValueError("The models do not expose the same ordered 13 held-out filenames")
    if any(sha256(path_a) != sha256(path_b) for path_a, path_b in zip(filenames_a, filenames_b)):
        raise ValueError("Held-out source image contents differ")

    outputs_a = nerfacto.datamanager.eval_dataset._dataparser_outputs
    outputs_b = splatfacto.datamanager.eval_dataset._dataparser_outputs
    if not torch.allclose(
        outputs_a.dataparser_transform.detach().cpu(),
        outputs_b.dataparser_transform.detach().cpu(), atol=1e-6, rtol=0,
    ):
        raise ValueError("Dataparser transforms differ")
    if abs(float(outputs_a.dataparser_scale) - float(outputs_b.dataparser_scale)) > 1e-7:
        raise ValueError("Dataparser scales differ")
    cameras_a = nerfacto.datamanager.eval_dataset.cameras
    cameras_b = splatfacto.datamanager.eval_dataset.cameras
    if not torch.allclose(
        cameras_a.camera_to_worlds.detach().cpu(),
        cameras_b.camera_to_worlds.detach().cpu(), atol=1e-5, rtol=0,
    ):
        raise ValueError("Held-out camera poses differ")
    return names_a


def metric_values(reference: torch.Tensor, prediction: torch.Tensor, lpips) -> dict[str, float]:
    if prediction.shape != reference.shape:
        raise ValueError(f"Render and reference shapes differ: {prediction.shape}, {reference.shape}")
    if reference.ndim != 3 or reference.shape[-1] != 3:
        raise ValueError(f"Expected HxWx3 RGB image, got {reference.shape}")
    reference = reference.clamp(0, 1).permute(2, 0, 1).unsqueeze(0)
    prediction = prediction.clamp(0, 1).permute(2, 0, 1).unsqueeze(0)
    lpips.reset()
    lpips_score = float(lpips(prediction, reference).item())
    lpips.reset()
    return {
        "psnr": float(peak_signal_noise_ratio(prediction, reference, data_range=1.0).item()),
        "ssim": float(structural_similarity_index_measure(prediction, reference, data_range=1.0).item()),
        "lpips": lpips_score,
    }


def normalized_rgb(image: torch.Tensor) -> torch.Tensor:
    """Convert decoded byte RGB to [0, 1] without rescaling model float output."""
    if image.dtype == torch.uint8:
        return image.to(torch.float32) / 255.0
    if not torch.is_floating_point(image):
        raise TypeError(f"Unsupported RGB image dtype: {image.dtype}")
    return image.to(torch.float32)


def run(nerfacto_config: Path, splatfacto_config: Path, output: Path) -> None:
    for config in (nerfacto_config, splatfacto_config):
        if not config.is_file():
            raise FileNotFoundError(config)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output}")

    config_a, pipeline_a, checkpoint_a, step_a = eval_setup(nerfacto_config, test_mode="test")
    config_b, pipeline_b, checkpoint_b, step_b = eval_setup(splatfacto_config, test_mode="test")
    if config_a.method_name != "nerfacto" or config_b.method_name != "splatfacto":
        raise ValueError("Expected nerfacto and splatfacto configs, in that order")
    filenames = verify_shared_geometry(pipeline_a, pipeline_b)
    if int(step_a) != 29999 or int(step_b) != 29999:
        raise ValueError(f"Unexpected checkpoint steps: {step_a}, {step_b}")

    pipeline_a.eval()
    pipeline_b.eval()
    lpips = LearnedPerceptualImagePatchSimilarity(net_type="alex", normalize=True).to(pipeline_b.device).eval()
    output.mkdir(parents=True, exist_ok=True)
    renders = output / "renders"
    renders.mkdir(exist_ok=True)
    per_image: list[dict] = []

    with torch.inference_mode():
        for index, (camera, batch) in enumerate(pipeline_b.datamanager.fixed_indices_eval_dataloader):
            if index >= len(filenames):
                raise ValueError("More evaluation cameras than test filenames")
            reference = normalized_rgb(batch["image"][..., :3].to(pipeline_b.device))
            height, width = reference.shape[:2]
            if int(camera.height.reshape(-1)[0]) != height or int(camera.width.reshape(-1)[0]) != width:
                raise ValueError(f"Camera/reference dimensions differ at {filenames[index]}")

            # Both models receive the exact same test camera, not their own
            # method-specific camera resolution or intrinsics.
            rgb_a = normalized_rgb(pipeline_a.model.get_outputs_for_camera(camera)["rgb"])
            rgb_b = normalized_rgb(pipeline_b.model.get_outputs_for_camera(camera)["rgb"])
            scores_a = metric_values(reference, rgb_a, lpips)
            scores_b = metric_values(reference, rgb_b, lpips)
            item = {
                "index": index,
                "reference_filename": filenames[index],
                "source_image_sha256": sha256(test_filenames(pipeline_b)[index]),
                "height": height,
                "width": width,
                "nerfacto": scores_a,
                "splatfacto": scores_b,
                "delta_splatfacto_minus_nerfacto": {
                    key: scores_b[key] - scores_a[key] for key in ("psnr", "ssim", "lpips")
                },
            }
            per_image.append(item)
            for label, tensor in (("reference", reference), ("nerfacto", rgb_a), ("splatfacto", rgb_b)):
                vutils.save_image(tensor.clamp(0, 1).permute(2, 0, 1).cpu(), renders / f"{index:04d}_{label}.png")

    if len(per_image) != len(filenames):
        raise ValueError(f"Expected {len(filenames)} images, evaluated {len(per_image)}")

    def aggregate(method: str) -> dict[str, dict[str, float]]:
        return {
            key: {
                "mean": fmean(item[method][key] for item in per_image),
                "sample_sd": stdev(item[method][key] for item in per_image),
            }
            for key in ("psnr", "ssim", "lpips")
        }

    summary = {
        "schema_version": "1.0",
        "record_type": "paired_offline_nerfacto_splatfacto_evaluation",
        "scene_id": "ns_poster",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol": {
            "canonical_camera_and_reference": "splatfacto test datamanager",
            "shared_test_image_count": len(per_image),
            "color_values": "Decoded uint8 RGB divided by 255; float RGB unchanged; all clamped to [0,1] for metrics and PNGs; no other color conversion",
            "mask": "none; entire decoded RGB image",
            "crop": "none",
            "lpips_backbone": "alex",
            "aggregation": "arithmetic mean and sample SD over 13 paired test images",
        },
        "sources": {
            "nerfacto": {
                "config": str(nerfacto_config), "config_sha256": sha256(nerfacto_config),
                "checkpoint": str(checkpoint_a), "checkpoint_sha256": sha256(Path(checkpoint_a)),
                "step": int(step_a),
            },
            "splatfacto": {
                "config": str(splatfacto_config), "config_sha256": sha256(splatfacto_config),
                "checkpoint": str(checkpoint_b), "checkpoint_sha256": sha256(Path(checkpoint_b)),
                "step": int(step_b),
            },
        },
        "metrics": {"nerfacto": aggregate("nerfacto"), "splatfacto": aggregate("splatfacto")},
        "limitations": [
            "One scene and 13 held-out camera poses; no claim of general superiority.",
            "Camera optimizer training modes differ between the original models.",
            "No Quest Nerfacto run or native FPS comparison was performed.",
        ],
    }
    (output / "per_image.json").write_text(json.dumps(per_image, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "metrics": summary["metrics"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--nerfacto-config", type=Path, required=True)
    argument_parser.add_argument("--splatfacto-config", type=Path, required=True)
    argument_parser.add_argument("--output", type=Path, required=True)
    arguments = argument_parser.parse_args()
    run(arguments.nerfacto_config, arguments.splatfacto_config, arguments.output)
