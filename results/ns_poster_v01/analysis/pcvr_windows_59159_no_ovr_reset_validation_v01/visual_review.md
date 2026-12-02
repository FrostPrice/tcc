# Revisão visual da série PC/Link 5×4

Foram examinadas as quatro folhas de contato geradas a partir dos **100 PNGs ADB** (`frame_01`–`frame_05` de cada uma das 20 runs). Todas mostram a cena da cadeira nos dois painéis de imagem, sem tela do PC Launch, tela preta ou mensagem `PC Disconnected` nas capturas. Os cinco PNGs de cada run são distintos em bytes. O operador confirmou cena visível e estável no headset ao final de cada sessão, conforme `operator_visual_status.txt`.

| Variante | Folha de contato | Observação visual descritiva |
|---|---|---|
| Baseline | [baseline](contact_sheet_baseline.png) | Cadeira e estrutura da cena reconhecíveis; aparência consistente entre as cinco runs. |
| 100k | [100k](contact_sheet_pruned100k.png) | Cadeira reconhecível; piso e bordas exibem mais pontos/irregularidade que a baseline. |
| 50k | [50k](contact_sheet_pruned50k.png) | Cadeira reconhecível, mas a degradação no piso e no fundo é mais evidente, com manchas e pontos dispersos. |
| Splatfacto-big | [splatfacto-big](contact_sheet_splatfacto_big.png) | Cadeira reconhecível; aparência consistente entre as cinco runs. |

Esta revisão não calcula PSNR, SSIM ou LPIPS; as capturas ADB não são imagens alinhadas a uma referência de avaliação. As folhas de contato não demonstram correção de profundidade, conforto, latência ou FPS no display do Quest. O relato do operador é a evidência para a estabilidade percebida durante as sessões.
