# Revisão da órbita nativa da baseline — `quest_orbit_baseline_fullcircle_r01`

## Integridade da coleta

- `completion.json`: `complete`, 144/144 confirmações, sem erro declarado.
- 144 PNGs de 3664 × 1920, 144 hashes SHA-256 distintos; nenhuma imagem pequena ou com cabeçalho PNG inválido passou pelo coletor.
- 144 marcadores com índices e ângulos únicos de 0,0° a 357,5°, espaçados em 2,5°.
- Erro de pose no instante do marcador: média de 0,00365 unidade Unity e 0,200°; máximos de 0,00632 unidade Unity e 0,331°. A escala da cena não é métrica.
- Vídeo integral `full_circle_all_frames_v01.mp4`: 144 quadros em ordem, 8 quadros/s, 18 s; nenhuma vista foi removida ou editada. A folha `contact_sheet_every_30_degrees_v01.png` amostra uniformemente um quadro a cada 30°.

## Observação visual

Na amostra uniforme de 12 vistas, a câmera percorre efetivamente lados diferentes da cadeira. Cadeira, cartaz e partes distintas do quarto permanecem identificáveis. Há manchas, distorção e descontinuidade nas regiões periféricas, sobretudo no fundo e no piso. A coloração da captura parece fortemente quente/alaranjada; isso é uma observação do framebuffer do Quest, não uma medição colorimétrica nem prova de equivalência com as imagens de referência. A folha de contato é apenas um índice visual; os 144 PNGs originais permanecem disponíveis.

## Métrica complementar e limites

O relatório Unity da sessão registrou 19.646 intervalos de quadro, média de 40,04 ms e mediana de 39,83 ms (aproximadamente 25 FPS), contra taxa XR informada de 72,00 Hz. A série inclui captura ADB e transições entre poses e **não substitui** a condição estacionária do protocolo. `unityGpuFrameTime` não produziu amostras; não deve ser tratado como tempo de GPU igual a zero.

As poses reais foram registradas quando cada marcador ficou pronto, antes do screenshot; eventual movimento da cabeça entre esses instantes não foi medido. Os PNGs são capturas do framebuffer via ADB, não uma aferição independente da fidelidade de cada olho. Esta execução nativa não permite inferir o comportamento no PCVR nem generalizar para outras cenas ou representações.
