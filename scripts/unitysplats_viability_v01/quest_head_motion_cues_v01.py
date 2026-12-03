#!/usr/bin/env python3
"""Cue a manual head-motion pilot when the existing app starts its measurement."""
import argparse
import subprocess
import time
from datetime import datetime, timezone

PHASES = [
    'Centro: permanecer parado por cinco segundos.',
    'Girar suavemente para a esquerda, cerca de quinze graus, em cinco segundos.',
    'Esquerda: permanecer parado por cinco segundos.',
    'Retornar suavemente ao centro em cinco segundos.',
    'Girar suavemente para a direita, cerca de quinze graus, em cinco segundos.',
    'Retornar suavemente ao centro em cinco segundos.',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', default='adb')
    args = parser.parse_args()
    subprocess.run([args.adb, 'get-state'], check=True)
    process = subprocess.Popen([args.adb, 'logcat', '-T', '1', '-v', 'brief', 'Unity:I', '*:S'],
                               stdout=subprocess.PIPE, text=True)
    print('Aguardando nova janela de medição. Inicie o coletor no outro terminal.', flush=True)
    try:
        for line in process.stdout:
            if 'Frame metrics measurement window started:' not in line:
                continue
            print(line.strip(), flush=True)
            start = time.monotonic()
            for index, instruction in enumerate(PHASES):
                time.sleep(max(0, start + 5 * index - time.monotonic()))
                print(f'{datetime.now(timezone.utc).isoformat()} | t={5*index:02d}s | {instruction}\a', flush=True)
            time.sleep(max(0, start + 30 - time.monotonic()))
            print('Fim dos movimentos. Permanecer parado enquanto a coleta termina.\a', flush=True)
            return
        raise RuntimeError('Logcat terminou sem detectar a janela de medição.')
    finally:
        process.terminate()
        process.wait()


if __name__ == '__main__':
    main()
