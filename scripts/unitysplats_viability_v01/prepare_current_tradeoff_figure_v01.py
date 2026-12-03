#!/usr/bin/env python3
"""Plot Gaussian count versus native application interval-derived FPS from v03."""

from __future__ import annotations

import csv
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "experiments/unitysplats_viability_v01/derived/results_consolidation_v03"
SVG = DERIVED / "quest_tradeoff_v03.svg"
PNG = ROOT / "latex/figuras/resultados/quest_tradeoff_v03.png"


def read_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return {row["representation"]: row for row in csv.DictReader(stream)}


def main() -> None:
    if SVG.exists() or PNG.exists():
        raise FileExistsError("Figura v03 já existe; não será sobrescrita")
    representations = read_rows(DERIVED / "representation_quality.csv")
    performance = read_rows(DERIVED / "quest_performance.csv")
    keys = ("baseline", "opacity_topk_100k", "opacity_topk_50k", "splatfacto_big")
    names = ("Baseline", "100k", "50k", "Big")
    colors = ("#2457a6", "#2f855a", "#7c3aed", "#c2410c")
    width, height, margin = 760, 430, 78
    max_count, max_fps = 470962.0, 65.0
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:DejaVu Sans,sans-serif;fill:#172033}.axis{stroke:#475569;stroke-width:1}.grid{stroke:#cbd5e1;stroke-width:1;stroke-dasharray:4 4}</style>',
        f'<line class="axis" x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}"/>',
        f'<line class="axis" x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}"/>',
        f'<text x="{width/2}" y="{height-20}" text-anchor="middle" font-size="14">Número de gaussianas</text>',
        f'<text x="20" y="{height/2}" text-anchor="middle" font-size="14" transform="rotate(-90 20 {height/2})">FPS derivado do tempo de quadro</text>',
    ]
    for fps in (0, 30, 60):
        y = height - margin - fps / max_fps * (height - 2 * margin)
        lines.extend([
            f'<line class="grid" x1="{margin}" y1="{y:.1f}" x2="{width-margin}" y2="{y:.1f}"/>',
            f'<text x="{margin-10}" y="{y+5:.1f}" text-anchor="end" font-size="12">{fps}</text>',
        ])
    for key, name, color in zip(keys, names, colors):
        count = int(representations[key]["gaussian_count"])
        fps = float(performance[key]["derived_application_fps"])
        x = margin + count / max_count * (width - 2 * margin)
        y = height - margin - fps / max_fps * (height - 2 * margin)
        lines.extend([
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{color}"/>',
            f'<text x="{x:.1f}" y="{y-12:.1f}" text-anchor="middle" font-size="12">{name}: {fps:.1f}</text>',
            f'<text x="{x:.1f}" y="{height-margin+18}" text-anchor="middle" font-size="11">{count:,}</text>',
        ])
    lines.extend([
        '<text x="78" y="28" font-size="12">Média de cinco execuções estacionárias por representação no Quest.</text>',
        '</svg>',
    ])
    SVG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run(["rsvg-convert", "--width", "1520", "--output", str(PNG), str(SVG)], check=True)
    print(f"CURRENT_TRADEOFF_FIGURE_OK: {PNG}")


if __name__ == "__main__":
    main()
