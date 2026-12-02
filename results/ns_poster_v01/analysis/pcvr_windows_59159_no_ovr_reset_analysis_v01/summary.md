# Análise descritiva PC/Link 5×4 sem reiniciar OVRServer

Fonte: [validação de 20 runs](../pcvr_windows_59159_no_ovr_reset_validation_v01/validation.json) e arquivos brutos `process_metrics.json` de cada pasta. Cada run é uma repetição; frames e amostras de processo dentro dela não são repetições independentes.

| Variante | n | Intervalo médio da aplicação (ms), média ± DP | Hz estimados pelo intervalo, faixa | p95 do intervalo (ms), faixa | Frames ≤ 13,889 ms, média | GPU Unity (ms), média | RAM Windows do player (MiB), média | GPU dedicada Windows do player (MiB), média |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 5 | 28.910 ± 0.076 | 34.50–34.74 | 30.835–31.110 | 0.0% | 28.62 | 674 | 955 |
| pruned100k | 5 | 23.909 ± 0.491 | 41.04–43.22 | 28.431–28.786 | 0.0% | 16.42 | 661 | 965 |
| pruned50k | 5 | 13.891 ± 0.006 | 71.93–72.00 | 14.305–14.408 | 49.4% | 10.58 | 638 | 954 |
| splatfacto_big | 5 | 55.551 ± 0.010 | 18.00–18.01 | 56.145–56.264 | 0.0% | 38.64 | 691 | 1018 |

## Leitura dos resultados

- A 50k se aproxima de 72 Hz pelo intervalo **médio** da aplicação, mas o p95 de cada run excede 13,889 ms e cerca de metade dos frames fica dentro desse orçamento. Portanto, as métricas não demonstram 72 FPS sustentados no headset.
- A 100k reduz o intervalo médio em relação à baseline; a 50k reduz mais, acompanhada por degradação visual mais evidente nas capturas. `splatfacto-big` apresenta o maior intervalo médio desta série.
- As medidas Unity e os contadores de RAM/GPU desta tabela pertencem ao **player Windows**. `windows_gpu_dedicated_usage_mean_mb` é memória dedicada do processo Windows, não VRAM do Quest.
- O headset exibiu a cena segundo os PNGs ADB e as confirmações do operador; estes dados não medem taxa de atualização entregue, latência, dropped frames do compositor ou conforto binocular.
- A série foi feita com driver NVIDIA 591.59 e Link v207 no headset/v208 no PC. Sua estabilidade observada não prova qual alteração corrigiu os travamentos anteriores.
