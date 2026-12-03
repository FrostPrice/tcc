#!/usr/bin/env python3
"""Extract the ground-truth and model halves of one Nerfstudio ``ns-eval`` pair.

Nerfstudio 1.1.5 writes ``eval_img_NNNN.png`` as a horizontal comparison
image: undistorted evaluation ground truth on the left and the model render on
the right. The output images intentionally stay below the ignored
``evaluation/**/renders`` tree; the JSON produced alongside them is provenance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def image_info(path: Path) -> tuple[int, int, str]:
    result = subprocess.run(
        ["magick", "identify", "-format", "%w %h %[channels]", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    width, height, mode = result.stdout.split(maxsplit=2)
    return int(width), int(height), mode


def image_record(path: Path, role: str) -> dict[str, object]:
    width, height, mode = image_info(path)
    return {"role": role, "filename": path.name, "sha256": sha256(path),
            "image_dimensions": [width, height], "mode": mode.split()[0]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eval-pair", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-pose-id", required=True)
    parser.add_argument("--test-index", type=int, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    pair = args.eval_pair.resolve()
    output_dir = args.output_dir.resolve()
    if not shutil.which("magick"):
        raise RuntimeError("ImageMagick 7 (`magick`) is required to extract the PNG pair.")
    if not pair.is_file():
        raise FileNotFoundError(f"Evaluation pair does not exist: {pair}")
    if output_dir.exists() and any(output_dir.iterdir()) and not args.force:
        raise FileExistsError(f"Output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    source_width, source_height, _ = image_info(pair)
    if source_width % 2:
        raise ValueError(
            f"Expected an even-width horizontal pair, got {source_width}x{source_height}: {pair}")
    half_width = source_width // 2
    ground_truth_path = output_dir / "ground_truth_undistorted.png"
    model_render_path = output_dir / "splatfacto_render.png"
    for geometry, output in (
        (f"{half_width}x{source_height}+0+0", ground_truth_path),
        (f"{half_width}x{source_height}+{half_width}+0", model_render_path),
    ):
        subprocess.run(
            ["magick", str(pair), "-crop", geometry, "+repage", "-strip",
             "-define", "png:exclude-chunk=date,time", str(output)],
            check=True,
        )

    metadata_path = output_dir / "eval_pair_provenance.json"
    metadata = {
        "schema_version": "1.0",
        "record_type": "nerfstudio_eval_pair_extraction",
        "reference_pose_id": args.reference_pose_id,
        "test_index": args.test_index,
        "pair_layout": {
            "axis": "horizontal",
            "left": "undistorted_evaluation_ground_truth",
            "right": "splatfacto_render",
            "validation": "manual inspection of the retained pair; do not infer this layout for another Nerfstudio version without checking it"
        },
        "source_pair": image_record(pair, "nerfstudio_ns_eval_pair"),
        "outputs": [
            image_record(ground_truth_path, "undistorted_evaluation_ground_truth"),
            image_record(model_render_path, "splatfacto_render")
        ],
        "limitations": [
            "This extracts Nerfstudio offline evaluation images only.",
            "It does not validate dataparser_transforms.json or make a Quest stereo screenshot pixel-comparable."
        ]
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"metadata": str(metadata_path), "outputs": metadata["outputs"]}, indent=2))


if __name__ == "__main__":
    main()
