#!/usr/bin/env python3
"""Audit a Nerfstudio 3D-GS PLY against UnitySplats' local attribute contract.

This is a read-only structural audit. It does not import into Unity, alter a PLY,
or establish visual equivalence on the Quest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path
from statistics import fmean


EXPECTED_PLY_SHA256 = "23e3b3d3cd47e1aa0ad1daf7df96c4bd620af9edaf7996ccb865f5b60b80bebb"
EXPECTED_VERTEX_COUNT = 195_760
SH_C0 = 0.28209479177387814
EXPECTED_PROPERTIES = (
    ["x", "y", "z", "nx", "ny", "nz"]
    + [f"f_dc_{index}" for index in range(3)]
    + [f"f_rest_{index}" for index in range(45)]
    + ["opacity"]
    + [f"scale_{index}" for index in range(3)]
    + [f"rot_{index}" for index in range(4)]
)


def sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def read_header(stream) -> tuple[list[str], int, int]:
    properties: list[str] = []
    vertex_count: int | None = None
    in_vertex = False
    while True:
        raw = stream.readline()
        if not raw:
            raise ValueError("PLY header ended before end_header.")
        try:
            line = raw.decode("ascii").rstrip("\r\n")
        except UnicodeDecodeError as exc:
            raise ValueError("PLY header is not ASCII.") from exc
        if line == "end_header":
            break
        fields = line.split()
        if fields[:2] == ["element", "vertex"] and len(fields) == 3:
            vertex_count = int(fields[2])
            in_vertex = True
        elif fields[:1] == ["element"]:
            in_vertex = False
        elif in_vertex and fields[:1] == ["property"] and len(fields) == 3:
            if fields[1] != "float":
                raise ValueError(f"Unsupported vertex property type: {fields[1]}.")
            properties.append(fields[2])
    if vertex_count is None:
        raise ValueError("PLY header has no vertex element.")
    return properties, vertex_count, stream.tell()


def summarize(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    size = len(ordered)

    def percentile(fraction: float) -> float:
        position = (size - 1) * fraction
        low = math.floor(position)
        high = math.ceil(position)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return {
        "minimum": min(ordered),
        "mean": fmean(ordered),
        "p05": percentile(0.05),
        "p50": percentile(0.50),
        "p95": percentile(0.95),
        "maximum": max(ordered),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ply", type=Path, required=True)
    parser.add_argument("--unitysplats-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    ply = args.ply.resolve()
    package_root = args.unitysplats_root.resolve()
    if sha256(ply) != EXPECTED_PLY_SHA256:
        raise SystemExit("PLY checksum differs from the frozen baseline artifact.")

    with ply.open("rb") as stream:
        properties, vertex_count, header_bytes = read_header(stream)
        if properties != EXPECTED_PROPERTIES:
            raise SystemExit("PLY property order differs from the expected Nerfstudio baseline layout.")
        if vertex_count != EXPECTED_VERTEX_COUNT:
            raise SystemExit(f"Unexpected vertex count: {vertex_count}.")
        record_size = len(properties) * 4
        expected_size = header_bytes + vertex_count * record_size
        actual_size = ply.stat().st_size
        if actual_size != expected_size:
            raise SystemExit(f"PLY size mismatch: {actual_size} != {expected_size}.")

        unpack = struct.Struct(f"<{len(properties)}f").unpack
        dc = [[], [], []]
        opacity: list[float] = []
        sh = [[], [], []]
        non_finite = 0
        for _ in range(vertex_count):
            values = unpack(stream.read(record_size))
            selected = values[6:9] + values[54:55] + values[9:54]
            non_finite += sum(not math.isfinite(value) for value in selected)
            for channel in range(3):
                dc[channel].append(values[6 + channel])
                sh[channel].extend(values[9 + channel * 15 : 9 + (channel + 1) * 15])
            opacity.append(values[54])

    if non_finite:
        raise SystemExit(f"Found {non_finite} non-finite DC, SH, or opacity values.")

    source_files = {
        "header_reader": package_root / "Runtime/GsplatAsset.cs",
        "uncompressed_importer": package_root / "Runtime/GsplatAssetUncompressed.cs",
        "spark_importer": package_root / "Runtime/GsplatAssetSpark.cs",
        "render_shader": package_root / "Runtime/Shaders/Gsplat.shader",
        "shader_library": package_root / "Runtime/Shaders/Gsplat.hlsl",
    }
    missing = [label for label, path in source_files.items() if not path.is_file()]
    if missing:
        raise SystemExit(f"UnitySplats source files missing: {', '.join(missing)}.")
    source_text = {label: path.read_text(encoding="utf-8") for label, path in source_files.items()}
    required_source_anchors = {
        "header_reader": [
            'case "f_dc_0":',
            'case "f_rest_0":',
            'if (tokens[2].StartsWith("f_rest_"))',
        ],
        "uncompressed_importer": [
            "properties[plyInfo.ColorOffset + 2]",
            "GsplatUtils.Sigmoid(properties[plyInfo.OpacityOffset])",
            "properties[bandOffset + k + plyInfo.SHOffset + shCoeffs * 2]",
        ],
        "spark_importer": [
            "properties[plyInfo.ColorOffset + 2]",
            "properties[shReadOffset + k + plyInfo.SHOffset + shCoeffs * 2]",
        ],
        "render_shader": ["color.rgb += EvalSH(sh, dir, _SHDegree);"],
        "shader_library": ["#define SH_C0 0.28209479177387814f"],
    }
    absent_anchors = {
        label: [anchor for anchor in anchors if anchor not in source_text[label]]
        for label, anchors in required_source_anchors.items()
    }
    absent_anchors = {label: anchors for label, anchors in absent_anchors.items() if anchors}
    if absent_anchors:
        raise SystemExit(f"UnitySplats attribute-contract anchors changed: {absent_anchors}.")

    report = {
        "schema_version": "1.0",
        "audit_id": "unitysplats_ply_attribute_audit_v01",
        "scope": "static_source_and_binary_contract_only",
        "ply": {
            "path": str(args.ply),
            "sha256": sha256(ply),
            "vertex_count": vertex_count,
            "header_bytes": header_bytes,
            "property_count": len(properties),
            "record_stride_bytes": record_size,
            "properties": properties,
        },
        "contract": {
            "f_dc_mapping": "f_dc_0,f_dc_1,f_dc_2 -> RGB",
            "f_rest_mapping": "f_rest_0..14=R; f_rest_15..29=G; f_rest_30..44=B",
            "sh_degree": 3,
            "sh_coefficients_per_channel": 15,
            "dc_shader_conversion": "rgb = f_dc * SH_C0 + 0.5",
            "sh_c0": SH_C0,
            "opacity_conversion_uncompressed": "sigmoid(opacity)",
            "source_coordinates": "RUB",
        },
        "attribute_statistics": {
            "f_dc": {"red": summarize(dc[0]), "green": summarize(dc[1]), "blue": summarize(dc[2])},
            "dc_display_before_gamma_to_linear": {
                "red": summarize([value * SH_C0 + 0.5 for value in dc[0]]),
                "green": summarize([value * SH_C0 + 0.5 for value in dc[1]]),
                "blue": summarize([value * SH_C0 + 0.5 for value in dc[2]]),
            },
            "f_rest": {"red": summarize(sh[0]), "green": summarize(sh[1]), "blue": summarize(sh[2])},
            "opacity_logits": summarize(opacity),
        },
        "unitysplats_local_source": {
            "package_root": str(args.unitysplats_root),
            "files_sha256": {label: sha256(path) for label, path in source_files.items()},
            "required_source_anchors": required_source_anchors,
        },
        "result": {
            "structural_contract_verified": True,
            "visual_equivalence_verified": False,
            "interpretation": (
                "The frozen PLY matches the local UnitySplats attribute layout and expected DC/SH "
                "transformations. This excludes a header/order/stride mismatch, but not a runtime "
                "shader, color-space, XR-composition, or renderer-path cause."
            ),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"ATTRIBUTE_AUDIT_OK: {args.output}")


if __name__ == "__main__":
    main()
