#!/usr/bin/env python3
"""Validate one native Quest / Windows PCVR screenshot pair at a declared head yaw.

The existing FullPoseOnce marker samples the tracked camera once, near 12 s after
launch. The protocol requests one host screenshot at approximately the same time.
This checks pose matching, not photometric equivalence or later head stability.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
from datetime import datetime
from pathlib import Path


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def vector(record: dict, key: str) -> tuple[float, float, float]:
    item = record[key]
    return tuple(float(item[axis]) for axis in ("x", "y", "z"))


def quaternion(record: dict, key: str) -> tuple[float, float, float, float]:
    item = record[key]
    values = tuple(float(item[axis]) for axis in ("x", "y", "z", "w"))
    norm = math.sqrt(sum(value * value for value in values))
    require(norm > 0, f"Quaternion inválido: {key}")
    return tuple(value / norm for value in values)


def forward(q: tuple[float, float, float, float]) -> tuple[float, float, float]:
    x, y, z, w = q
    return (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))


def signed_yaw_degrees(reference: tuple[float, ...], observed: tuple[float, ...]) -> float:
    rx, _, rz = forward(reference)
    ox, _, oz = forward(observed)
    require(math.hypot(rx, rz) > 0.2 and math.hypot(ox, oz) > 0.2,
            "Direção horizontal insuficiente para validar o yaw.")
    return math.degrees(math.atan2(rz * ox - rx * oz, rx * ox + rz * oz))


def quaternion_distance_degrees(first: tuple[float, ...], second: tuple[float, ...]) -> float:
    dot = abs(sum(a * b for a, b in zip(first, second)))
    return math.degrees(2 * math.acos(min(1.0, dot)))


def distance(first: tuple[float, ...], second: tuple[float, ...]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(first, second)))


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.strip().replace("Z", "+00:00"))


def read_run(run_dir: Path) -> dict:
    require(run_dir.is_dir(), f"Diretório de execução ausente: {run_dir}")
    markers = sorted((run_dir / "visual_evaluation").glob("tracked_pose_*.json"))
    require(len(markers) == 1, f"Esperado um marcador de pose em {run_dir}; encontrados {len(markers)}")
    marker = json.loads(markers[0].read_text(encoding="utf-8"))
    metadata_path = run_dir / "run_metadata.json"
    require(metadata_path.is_file(), f"Metadados ausentes: {metadata_path}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    frame_paths = sorted((run_dir / "screenshot_sequence").glob("frame_*.png"))
    require(frame_paths, f"Nenhuma captura estéreo em {run_dir}")
    marker_time = utc(marker["completedAtUtc"])
    timed_frames = []
    for candidate in frame_paths:
        candidate_timestamp = candidate.with_suffix(".utc.txt")
        require(candidate_timestamp.is_file(), f"Timestamp da captura ausente: {candidate_timestamp}")
        captured_at = utc(candidate_timestamp.read_text(encoding="utf-8"))
        timed_frames.append((abs((captured_at - marker_time).total_seconds()), candidate, captured_at))
    gap_seconds, frame, frame_time = min(timed_frames)
    with frame.open("rb") as stream:
        header = stream.read(24)
        stream.seek(-12, 2)
        trailer = stream.read(12)
    require(header[:8] == PNG_SIGNATURE and header[12:16] == b"IHDR",
            f"Captura PNG inválida: {frame}")
    require(trailer[4:8] == b"IEND", f"Captura PNG truncada: {frame}")
    width, height = struct.unpack(">II", header[16:24])
    require(width > 0 and height > 0, f"Dimensões inválidas: {frame}")
    return {
        "run_id": metadata["run_id"],
        "run_dir": str(run_dir),
        "execution_scope": metadata.get("execution_scope", "native_quest_android"),
        "condition_id": metadata.get("condition_id"),
        "viewpoint_id": metadata.get("viewpoint_id", ""),
        "expected_variant_id": metadata.get("expected_variant_id"),
        "expected_representation_variant_id": metadata.get("expected_representation_variant_id"),
        "variant_id": marker["variantId"],
        "representation_variant_id": marker["representationVariantId"],
        "reference_pose_id": marker["referencePoseId"],
        "reference_frame": marker["referenceFrame"],
        "alignment_mode": marker["alignmentMode"],
        "alignment_completed": marker["alignmentCompleted"],
        "target_position": vector(marker, "targetPosition"),
        "observed_position": vector(marker, "observedPosition"),
        "target_rotation": quaternion(marker, "targetRotation"),
        "observed_rotation": quaternion(marker, "observedRotation"),
        "yaw_degrees": signed_yaw_degrees(
            quaternion(marker, "targetRotation"), quaternion(marker, "observedRotation")),
        "marker_time_utc": marker_time.isoformat(),
        "screenshot_time_utc": frame_time.isoformat(),
        "screenshot_marker_gap_seconds": gap_seconds,
        "screenshot_sequence_count": len(frame_paths),
        "screenshot": str(frame),
        "screenshot_width": width,
        "screenshot_height": height,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quest-run", type=Path, required=True)
    parser.add_argument("--pcvr-run", type=Path, required=True)
    parser.add_argument("--viewpoint-id", required=True)
    parser.add_argument("--target-yaw-degrees", type=float, required=True)
    parser.add_argument("--target-tolerance-degrees", type=float, default=5.0)
    parser.add_argument("--pair-tolerance-degrees", type=float, default=4.0)
    parser.add_argument("--position-tolerance-unity-units", type=float, default=0.08)
    parser.add_argument("--max-screenshot-marker-gap-seconds", type=float, default=5.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    require(args.viewpoint_id in ("center", "left20", "right20"), "viewpoint-id desconhecido")
    expected_yaw = {"center": 0.0, "left20": -20.0, "right20": 20.0}[args.viewpoint_id]
    require(args.target_yaw_degrees == expected_yaw,
            f"{args.viewpoint_id} exige yaw {expected_yaw:+.0f}°")
    quest = read_run(args.quest_run)
    pcvr = read_run(args.pcvr_run)
    errors = []
    for label, run in (("quest", quest), ("pcvr", pcvr)):
        if run["viewpoint_id"] != args.viewpoint_id and not (args.viewpoint_id == "center" and not run["viewpoint_id"]):
            errors.append(f"{label}: viewpoint_id divergente ou ausente")
        if run["condition_id"] != "static_reference":
            errors.append(f"{label}: condição não é static_reference")
        if run["expected_variant_id"] != run["variant_id"] or \
           run["expected_representation_variant_id"] != run["representation_variant_id"]:
            errors.append(f"{label}: marcador e configuração esperada divergem")
        if not run["alignment_completed"] or run["alignment_mode"] != "FullPoseOnce":
            errors.append(f"{label}: alinhamento FullPoseOnce não confirmado")
        if abs(run["yaw_degrees"] - args.target_yaw_degrees) > args.target_tolerance_degrees:
            errors.append(f"{label}: yaw {run['yaw_degrees']:.2f}° fora de {args.target_yaw_degrees:+.0f}° ± {args.target_tolerance_degrees:.1f}°")
        if run["screenshot_marker_gap_seconds"] > args.max_screenshot_marker_gap_seconds:
            errors.append(f"{label}: captura a {run['screenshot_marker_gap_seconds']:.1f} s do marcador")
    for key in ("variant_id", "representation_variant_id", "reference_pose_id", "reference_frame"):
        if quest[key] != pcvr[key]:
            errors.append(f"Identidade divergente: {key}")
    if quest["execution_scope"] != "native_quest_android" or pcvr["execution_scope"] != "desktop_streaming_diagnostic":
        errors.append("Rotas Quest nativo / PCVR invertidas ou não identificadas")
    target_difference = quaternion_distance_degrees(quest["target_rotation"], pcvr["target_rotation"])
    pair_difference = quaternion_distance_degrees(quest["observed_rotation"], pcvr["observed_rotation"])
    position_difference = distance(quest["observed_position"], pcvr["observed_position"])
    if target_difference > 0.5:
        errors.append(f"Pose de referência divergente entre rotas: {target_difference:.2f}°")
    if pair_difference > args.pair_tolerance_degrees:
        errors.append(f"Orientações observadas divergem {pair_difference:.2f}°")
    if position_difference > args.position_tolerance_unity_units:
        errors.append(f"Posições observadas divergem {position_difference:.3f} unidade(s) Unity")
    report = {
        "schema_version": "1.0",
        "record_type": "cross_platform_viewpoint_pair_validation",
        "viewpoint_id": args.viewpoint_id,
        "target_yaw_degrees": args.target_yaw_degrees,
        "accepted": not errors,
        "errors": errors,
        "target_rotation_difference_degrees": target_difference,
        "observed_rotation_difference_degrees": pair_difference,
        "observed_position_difference_unity_units": position_difference,
        "quest": {key: value for key, value in quest.items() if not key.endswith("_rotation") and not key.endswith("_position")},
        "pcvr": {key: value for key, value in pcvr.items() if not key.endswith("_rotation") and not key.endswith("_position")},
        "limitations": [
            "A pose é amostrada uma vez; a captura próxima ao marcador não mede movimento posterior.",
            "A correspondência geométrica não comprova igualdade de cor, brilho ou qualidade óptica entre rotas.",
            "A escala da cena não foi calibrada em metros; o limite de posição está em unidades Unity.",
        ],
    }
    if args.output:
        require(not args.output.exists(), f"A saída já existe e não será sobrescrita: {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
