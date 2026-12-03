#!/usr/bin/env python3
"""Render descriptive native Quest/PCVR comparisons from retained CSV summaries."""
import csv
import html
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / 'experiments/unitysplats_viability_v01/derived'
OUT = ROOT / 'latex/figuras/resultados'


def rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def chart(name, title, ylabel, native, pcvr, maximum, ticks):
    labels = ['Baseline', 'Poda 100k', 'Poda 50k', 'Big (diagnóstico)']
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="560" viewBox="0 0 1000 560">',
           '<rect width="1000" height="560" fill="white"/>',
           '<style>text{font-family:DejaVu Sans,sans-serif;fill:#222}</style>',
           f'<text x="500" y="32" text-anchor="middle" font-size="21">{html.escape(title)}</text>']
    for tick in ticks:
        y = 415 - tick / maximum * 315
        svg += [f'<path d="M85 {y} H960" stroke="#ddd"/>',
                f'<text x="72" y="{y+5}" text-anchor="end" font-size="16">{tick}</text>']
    for i, label in enumerate(labels):
        center = 190 + i * 220
        for offset, value, color in [(-58, native[i], '#356fa3'), (4, pcvr[i], '#b56528')]:
            height = value / maximum * 315
            svg += [f'<rect x="{center+offset}" y="{415-height}" width="54" height="{height}" fill="{color}"/>',
                    f'<text x="{center+offset+27}" y="{405-height}" text-anchor="middle" font-size="16">{value:.2f}</text>']
        svg.append(f'<text x="{center}" y="445" text-anchor="middle" font-size="16">{label}</text>')
    svg += [f'<text transform="translate(24 260) rotate(-90)" text-anchor="middle" font-size="17">{html.escape(ylabel)}</text>',
            '<rect x="250" y="475" width="20" height="20" fill="#356fa3"/>',
            '<text x="280" y="492" font-size="16">Quest nativo</text>',
            '<rect x="540" y="475" width="20" height="20" fill="#b56528"/>',
            '<text x="570" y="492" font-size="16">PCVR / Horizon Link</text>',
            '<text x="500" y="535" text-anchor="middle" font-size="14">Nativo: 5 execuções por variante principal; PCVR: 1. Big: 1 em cada rota.</text>', '</svg>']
    source = OUT / f'{name}.svg'
    source.write_text('\n'.join(svg), encoding='utf-8')
    subprocess.run(['rsvg-convert', '--width', '2000', '--output', str(OUT/f'{name}.png'), str(source)], check=True)


def main():
    quest = rows(DERIVED / 'results_consolidation_v02/quest_performance.csv')
    pc = rows(DERIVED / 'desktop_horizon_link_pcvr_analysis_v01/per_run_summary.csv')
    expected = ['baseline_v01', 'opacity_topk_100k_v01', 'opacity_topk_50k_v01', 'splatfacto_big_v01']
    assert [r['representation_id'] for r in pc] == expected
    assert [r['representation'] for r in quest] == ['baseline', 'opacity_topk_100k', 'opacity_topk_50k', 'splatfacto_big']
    OUT.mkdir(parents=True, exist_ok=True)
    chart('quest_pcvr_frame_time_v01', 'Intervalo médio entre quadros da aplicação', 'Tempo (ms)',
          [float(r['application_frame_time_ms']) for r in quest],
          [float(r['application_interval_ms_mean']) for r in pc], 75, [0, 15, 30, 45, 60, 75])
    chart('quest_pcvr_frame_rate_v01', 'Taxa derivada do intervalo médio entre quadros', 'Taxa estimada (quadros/s)',
          [float(r['application_fps_from_frame_time']) for r in quest],
          [float(r['estimated_hz_from_interval_mean']) for r in pc], 90, [0, 15, 30, 45, 60, 75, 90])
    for q, p in zip(quest, pc):
        reduction = 100*(1-float(p['application_interval_ms_mean'])/float(q['application_frame_time_ms']))
        print(q['representation'], f'reduction_ms_percent={reduction:.2f}',
              'working_set_mib='+p['windows_working_set_mb_mean'],
              'gpu_dedicated_mib='+p['windows_gpu_dedicated_usage_mb_mean'])


if __name__ == '__main__':
    main()
