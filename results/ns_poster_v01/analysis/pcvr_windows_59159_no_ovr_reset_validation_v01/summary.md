# Validação da série PC/Link 5×4 sem reinício do OVRServer

Métricas abaixo são do player Unity no PC Windows; Hz é estimado a partir do intervalo médio dos frames da aplicação. Não é FPS medido pelo display Android do Quest.

Runs com validação técnica e confirmação do operador: 20/20.

| Variante | n | Splats | Intervalo médio por run (ms), média ± DP | Faixa de Hz estimados | p95 por run (ms), faixa |
|---|---:|---:|---:|---:|---:|
| baseline | 5 | 195760 | 28.910 ± 0.076 | 34.50–34.74 | 30.835–31.110 |
| pruned100k | 5 | 100000 | 23.909 ± 0.491 | 41.04–43.22 | 28.431–28.786 |
| pruned50k | 5 | 50000 | 13.891 ± 0.006 | 71.93–72.00 | 14.305–14.408 |
| splatfacto_big | 5 | 470962 | 55.551 ± 0.010 | 18.00–18.01 | 56.145–56.264 |

## Limites

- Cada run contém uma janela de medição Unity de 30 s dentro da coleta externa de 75 s. Os frames de uma run não são réplicas independentes.
- ADB mostra o framebuffer transmitido ao Quest. As imagens não medem FPS, latência, VRAM ou conforto do headset.
- Memória e GPU em `process_metrics.json` pertencem ao processo Windows do player, não ao Quest.
- O descompasso Link v207/v208 permanece; a estabilidade observada não estabelece sua causa.
- A inspeção visual das folhas de contato complementa a validação de arquivo e a confirmação do operador.
