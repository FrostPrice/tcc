#!/usr/bin/env python3
"""Create a deterministic top-k 3D-GS PLY variant ranked by stored opacity."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
from datetime import datetime, timezone
from pathlib import Path


SCALAR_TYPES = {
    "char": ("b", 1), "uchar": ("B", 1), "short": ("h", 2),
    "ushort": ("H", 2), "int": ("i", 4), "uint": ("I", 4),
    "float": ("f", 4), "double": ("d", 8),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def display_path(path: Path, repository_root: Path) -> str:
    """Use repository-relative paths when possible, including verification outputs."""
    try:
        return str(path.relative_to(repository_root))
    except ValueError:
        return str(path)


def read_header(path: Path) -> tuple[bytes, list[str], int, int, int]:
    with path.open("rb") as stream:
        header = bytearray()
        while True:
            line = stream.readline()
            if not line:
                raise ValueError("PLY header ended before end_header.")
            header.extend(line)
            if line == b"end_header\n":
                break
    lines = header.decode("ascii").splitlines()
    if "format binary_little_endian 1.0" not in lines:
        raise ValueError("Only binary_little_endian PLY 1.0 is supported.")
    vertex_count = None
    properties: list[tuple[str, str]] = []
    in_vertex = False
    for line in lines:
        parts = line.split()
        if parts[:2] == ["element", "vertex"]:
            vertex_count = int(parts[2])
            in_vertex = True
        elif parts and parts[0] == "element":
            in_vertex = False
        elif in_vertex and parts[:1] == ["property"]:
            if len(parts) != 3 or parts[1] not in SCALAR_TYPES:
                raise ValueError(f"Unsupported vertex property: {line}")
            properties.append((parts[1], parts[2]))
    if vertex_count is None:
        raise ValueError("PLY has no vertex element.")
    try:
        opacity_index = [name for _, name in properties].index("opacity")
    except ValueError as error:
        raise ValueError("PLY vertex properties have no opacity field.") from error
    offset = sum(SCALAR_TYPES[type_name][1] for type_name, _ in properties[:opacity_index])
    stride = sum(SCALAR_TYPES[type_name][1] for type_name, _ in properties)
    if properties[opacity_index][0] != "float":
        raise ValueError("Only float opacity is supported.")
    return bytes(header), lines, vertex_count, stride, offset


def replace_header(header_lines: list[str], count: int, source_sha256: str) -> bytes:
    output = []
    for line in header_lines:
        if line.startswith("element vertex "):
            output.append(f"element vertex {count}")
        elif line == "end_header":
            output.append("comment Derived by opacity_topk_v01; retained full records without attribute conversion")
            output.append(f"comment Source SHA-256: {source_sha256}")
            output.append("end_header")
        else:
            output.append(line)
    return ("\n".join(output) + "\n").encode("ascii")


def sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def main() -> None:
    repository_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path,
        default=repository_root / "experiments/baseline_v01/exp_ns_poster_baseline_v01_baseline_v01.ply")
    parser.add_argument(
        "--output", type=Path,
        default=repository_root / "experiments/pruning_v01/exp_ns_poster_opacity_topk_100k_v01.ply")
    parser.add_argument("--count", type=int, default=100_000)
    parser.add_argument(
        "--variant-id", default="opacity_topk_100k_v01",
        help="Identifier recorded in the generated artifact report.")
    parser.add_argument(
        "--report", type=Path,
        default=repository_root / "experiments/pruning_v01/opacity_topk_100k_artifact.json")
    args = parser.parse_args()
    if args.count <= 0:
        raise ValueError("--count must be positive.")
    input_path = args.input.resolve()
    output_path = args.output.resolve()
    report_path = args.report.resolve()
    if not input_path.is_file():
        raise FileNotFoundError(input_path)
    if output_path == input_path:
        raise ValueError("Output must not overwrite the frozen baseline PLY.")

    header, header_lines, source_count, stride, opacity_offset = read_header(input_path)
    if args.count > source_count:
        raise ValueError(f"Requested {args.count} records from only {source_count}.")
    expected_size = len(header) + source_count * stride
    if input_path.stat().st_size != expected_size:
        raise ValueError("Source PLY size does not match its header and record layout.")

    opacities: list[tuple[float, int]] = []
    record = bytearray(stride)
    with input_path.open("rb") as stream:
        stream.seek(len(header))
        for index in range(source_count):
            if stream.readinto(record) != stride:
                raise ValueError("Source PLY ended during vertex records.")
            opacities.append((struct.unpack_from("<f", record, opacity_offset)[0], index))
    ranked = sorted(opacities, key=lambda item: (-item[0], item[1]))
    selected = {index for _, index in ranked[:args.count]}
    threshold_logit = ranked[args.count - 1][0]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_header = replace_header(header_lines, args.count, sha256(input_path))
    with input_path.open("rb") as source, output_path.open("wb") as output:
        source.seek(len(header))
        output.write(output_header)
        for index in range(source_count):
            if source.readinto(record) != stride:
                raise ValueError("Source PLY ended during output write.")
            if index in selected:
                output.write(record)

    _, _, output_count, output_stride, _ = read_header(output_path)
    expected_output_size = len(output_header) + output_count * output_stride
    if output_count != args.count or output_stride != stride or output_path.stat().st_size != expected_output_size:
        raise ValueError("Output PLY validation failed.")
    report = {
        "schema_version": "1.0",
        "variant_id": args.variant_id,
        "method": "rank stored opacity logits descending; ties by source vertex index ascending; emit selected records in source order",
        "source_ply": display_path(input_path, repository_root),
        "source_sha256": sha256(input_path),
        "source_size_bytes": input_path.stat().st_size,
        "source_gaussian_count": source_count,
        "output_ply": display_path(output_path, repository_root),
        "output_sha256": sha256(output_path),
        "output_size_bytes": output_path.stat().st_size,
        "output_gaussian_count": output_count,
        "record_stride_bytes": stride,
        "opacity_field": "stored Nerfstudio opacity logit",
        "selection_threshold_logit": threshold_logit,
        "selection_threshold_sigmoid": sigmoid(threshold_logit),
        "attributes_preserved": "complete binary vertex records, including position, normals, DC, SH rest, opacity, scale and rotation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"PLY_PRUNING_OK: {output_path}; retained={output_count}/{source_count}; sha256={report['output_sha256']}")


if __name__ == "__main__":
    main()
