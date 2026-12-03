# Scripts experimentais do TCC III

Esta pasta versiona as rotinas usadas na poda, avaliação, validação e consolidação do estudo de caso `ns_poster_v01`. As cópias foram organizadas por iteração de origem; os scripts locais em `experiments/` continuam como arquivo histórico e não são necessários para localizar o código publicado. Os caminhos calculados a partir da posição do arquivo foram ajustados para esta pasta. As entradas e saídas continuam identificadas pelos mesmos nomes de experimento.

- `pruning_v01/`: poda determinística por opacidade e comparação da série nativa.
- `unitysplats_viability_v01/`: avaliação pareada Nerfacto/Splatfacto, auditorias, análise de Quest e PCVR, validação das séries e preparação de tabelas e figuras.
- O código da aplicação e da instrumentação Unity está em [`SplatVRLabUnity/Assets/Research/`](../SplatVRLabUnity/Assets/Research/); os scripts de coleta vinculados ao projeto Unity permanecem em [`SplatVRLabUnity/scripts/`](../SplatVRLabUnity/scripts/). O notebook de treinamento está em [`desenvolvimento.ipynb`](../desenvolvimento.ipynb).

Execute os comandos a partir da raiz do repositório. Exemplos de entrada para as duas rotinas centrais:

```sh
python3 scripts/pruning_v01/prune_ply_opacity_topk.py \
  --input /caminho/para/baseline.ply \
  --output /caminho/para/variante_100k.ply \
  --count 100000 \
  --variant-id opacity_topk_100k_v01 \
  --report /caminho/para/variante_100k.json

python3 scripts/unitysplats_viability_v01/evaluate_nerf_3dgs_paired_v01.py \
  --nerfacto-config /caminho/para/nerfacto/config.yml \
  --splatfacto-config /caminho/para/splatfacto/config.yml \
  --output /caminho/para/avaliacao_pareada
```

A poda usa apenas a biblioteca padrão do Python. A avaliação pareada requer o ambiente Nerfstudio 1.1.5 documentado no notebook, com PyTorch, TorchVision e TorchMetrics. Algumas validações usam Python 3.11+ e Pillow; os scripts de figuras em shell usam Bash, ImageMagick (`magick` ou `montage`) e, em um caso, `rsvg-convert`. As demais análises em Python usam majoritariamente a biblioteca padrão; consulte o cabeçalho de cada script para entradas e versões específicas.

Os scripts de consolidação e parte das auditorias esperam os manifestos e as evidências completas em `experiments/`, conforme os caminhos no código. O recorte público em [`results/ns_poster_v01/`](../results/ns_poster_v01/README.md) contém medições selecionadas e somas SHA-256, mas não inclui checkpoints, PLYs, APKs, vídeos nem todas as capturas. Por isso, uma cópia limpa do repositório permite examinar o código e os resultados publicados, porém não reproduz todas as etapas que dependem desses artefatos volumosos. Nenhum script deve ser executado sobre a pasta de resultados publicada sem conferir seus caminhos de saída e a disponibilidade das entradas exigidas.
