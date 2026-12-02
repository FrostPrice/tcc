# Validação das órbitas nativas — variantes restantes

## Protocolo e integridade

Foram examinadas as execuções `quest_orbit_pruned100k_fullcircle_r01`, `quest_orbit_pruned50k_fullcircle_r01` e `quest_orbit_splatfacto_big_fullcircle_r01`. Em cada diretório, `completion.json` registra `complete` e 144/144 confirmações; há 144 marcadores e 144 PNGs distintos e decodificáveis, todos com 3664 × 1920 pixels e sem quadros quase pretos pela média global dos valores de pixel. Os ângulos registrados cobrem 0° a 357,5° em passos de 2,5°. A sequência completa de alvos de câmera, pivô e raio coincide exatamente com a baseline nativa. Os SHA-256 dos três APKs locais coincidem com `apk_sha256.txt`. Os relatórios confirmam Quest 3S, Android/Vulkan, `FullPoseOnce`, variante e contagem de gaussianas esperadas.

| Representação | Gaussianas | Maior erro de posição no marcador (unidade Unity) | Maior erro de rotação no marcador | Intervalo médio de quadro | P95 | Amostras |
|---|---:|---:|---:|---:|---:|---:|
| 100k | 100.000 | 0,00428 | 0,000° | 24,26 ms | 26,66 ms | 32.872 |
| 50k | 50.000 | 0,00836 | 0,000° | 15,90 ms | 17,82 ms | 53.014 |
| splatfacto-big | 470.962 | 0,00902 | 0,194° | 64,30 ms | 71,88 ms | 12.748 |

O intervalo de referência a 72 Hz é 13,89 ms. Os valores acima vieram de `applicationFrameInterval` nos JSONs Unity das respectivas sessões. A série inclui as esperas/capturas ADB e transições da órbita; não é equivalente ao protocolo estacionário de desempenho. `unityGpuFrameTime` não registrou amostras. Não foi medida a fidelidade binocular independentemente, o conforto nem a estabilidade com movimento natural da cabeça.

## Revisão visual

As folhas de contato usam a mesma regra pré-definida em todas as variantes: um PNG a cada 30°, nos índices 0000, 0012, ..., 0132. Os vídeos integrais incluem todos os 144 PNGs em ordem, a 8 quadros/s e 18 s, sem seleção, cortes ou tratamento de imagem. São índices de inspeção, não medidas de PSNR/SSIM/LPIPS ou demonstração de fluidez em tempo real.

- Na 100k, a cadeira permanece reconhecível em toda a amostra. Há descontinuidade/manchas no fundo e no piso, mais visíveis que na baseline nas vistas pareadas.
- Na 50k, a cadeira ainda é reconhecível, mas o piso, partes do fundo e alguns contornos da cadeira apresentam fragmentação e borrões mais intensos que na 100k.
- Na `splatfacto-big`, o piso, a estrutura da cadeira e objetos de fundo ficam relativamente mais definidos nas vistas pareadas. Persistem distorção e manchas nas periferias e regiões superiores; a melhor aparência não compensa por si só o intervalo de quadro muito acima do orçamento de 72 Hz.

A coloração alaranjada está presente nos PNGs de todas as variantes; trata-se de observação do framebuffer capturado via ADB, não de avaliação colorimétrica. Um PNG decodificável e não preto não garante que cada olho esteja visualmente correto em uso. As poses reais foram registradas antes do `screencap`; movimento eventual do headset entre esses instantes não foi aferido.

## Artefatos

Cada execução tem `completion.json`, `poses/`, `screenshots/`, relatório `unitysplats_viability_*.json`, `contact_sheet_every_30_degrees_v01.png` e `full_circle_all_frames_v01.mp4` no próprio diretório em `evidence/`.

Nota de rastreabilidade: a [milestone 0111](../../../milestones/0111_recuperacao_relatorio_orbita_50k.md) documenta a recuperação de uma coleta 50k anterior, terminada às 23:34:12 UTC. Segundo o responsável pela coleta, aquele diretório foi apagado antes de repetir a execução sob o mesmo identificador. Portanto, todos os arquivos atualmente presentes em `quest_orbit_pruned50k_fullcircle_r01` pertencem à nova coleta, terminada às 23:53:35 UTC. O relatório anterior não integra o conjunto atual e as duas sessões não devem ser combinadas.
