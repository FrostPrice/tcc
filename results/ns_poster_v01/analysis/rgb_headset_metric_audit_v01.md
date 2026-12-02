# Auditoria de métricas RGB × Quest nativo × PCVR

## Objetivo

Verificar se as capturas já preservadas permitem calcular PSNR, SSIM e LPIPS das quatro representações contra a mesma imagem RGB de referência.

## Evidência examinada

- Referência RGB `frame_00001.png`: 1080 × 1920 pixels em `latex/figuras/projeto/_originais/`; a pose selecionada consta de `experiments/unitysplats_viability_v01/reference_pose.json`.
- Série estacionária nativa: `quest_native/static/*/screenshot.png`, com quadros estereoscópicos ADB de 3664 × 1920 pixels para as quatro representações.
- Série estacionária PCVR: `pcvr_windows/static/*/screenshot.png`, também com quadros estereoscópicos ADB de 3664 × 1920 pixels. Há ainda renderizações monoscópicas de 540 × 960 pixels em `visual_evaluation/`.
- Órbitas nativa e PCVR: 144 PNGs de 3664 × 1920 pixels por representação em cada rota, com poses virtuais correspondentes entre rotas. Não há fotografias RGB do dataset nessas 144 poses.

## Resultado da auditoria

Não há um conjunto de pares RGB × nativo × PCVR com a mesma câmera, projeção, resolução e tratamento de imagem para as quatro representações. Os quadros ADB contêm a composição estereoscópica do headset. A renderização monoscópica PCVR da pose `frame_00001` também mostrou enquadramento diferente do RGB após redução de tamanho; o manifesto do experimento já registra divergência entre os parâmetros intrínsecos usados na captura e o pré-processamento da avaliação Nerfstudio. Redimensionar ou recortar esses arquivos sem calibração não estabelece correspondência de pixels.

Por isso, **nenhum valor de PSNR, SSIM ou LPIPS entre RGB e as duas rotas foi calculado**. Os valores offline existentes para as quatro representações permanecem válidos apenas no protocolo de vistas retidas e não representam qualidade de imagem do framebuffer nativo ou PCVR.

## Próxima coleta necessária

Para cada representação e rota, renderizar e preservar imagens monoscópicas nas mesmas poses RGB retidas, com intrínsecos, resolução, transformação, espaço de cor e política de recorte/máscara idênticos. Registrar o identificador da vista, a variante e a rota em cada arquivo antes de calcular as três métricas.
