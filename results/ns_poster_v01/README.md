# Resultados publicados — cena `ns_poster`

Este recorte versionado acompanha as tabelas e a análise do TCC. Os arquivos foram copiados de `experiments/results/ns_poster_v01/`, que permanece como arquivo local completo da coleta. Cada caminho mantém o identificador da variante e da execução. `SHA256SUMS.tsv` relaciona o arquivo publicado ao SHA-256 da origem e ao SHA-256 da cópia; diferenças indicam a substituição de caminhos pessoais nos campos de metadados JSON.

As rotinas de poda, avaliação e consolidação usadas no estudo estão descritas em [`scripts/README.md`](../../scripts/README.md). Parte delas requer os artefatos completos mantidos fora do recorte versionado, como indicado nessa documentação.

- `offline/`: métricas Nerfstudio e métricas por imagem das variantes podadas, incluindo a reexecução limpa no Colab.
- `quest_native/static/`: relatórios brutos da aplicação, CSV do OVR Metrics, metadados de execução e marcadores de pose das 20 execuções da série principal.
- `pcvr_windows/static/`: relatórios brutos da aplicação, amostras do processo Windows, registros de build e validação das 20 execuções da série principal.
- `quest_native/orbit/` e `pcvr_windows/orbit/`: registros de poses, conclusão e validação das quatro trajetórias por rota. Os intervalos desses registros incluem pausas de captura e não medem FPS em movimento livre.
- `analysis/`: tabelas derivadas, métricas por pose/olho, resumos e verificações. A consolidação usada no texto é `results_consolidation_v03/`; as versões anteriores são históricas.

Para conferir a integridade dos arquivos publicados, execute na raiz do repositório:

```sh
python - <<'PY'
import csv, hashlib
from pathlib import Path
root = Path('results/ns_poster_v01')
with (root / 'SHA256SUMS.tsv').open(newline='') as stream:
    for row in csv.DictReader(stream, delimiter='\t'):
        data = (root / row['path']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == row['published_sha256'], row['path']
print('Integridade dos arquivos publicados confirmada.')
PY
```

Os caminhos pessoais de Drive e Windows presentes em 14 JSON de metadados foram substituídos por `<EXPERIMENT_DRIVE>`, `<LOCAL_CHECKOUT>` ou `<LOCAL_USER_HOME>` antes da publicação. Os valores numéricos não foram alterados. O inventário preserva o hash da origem para auditoria local.

Checkpoints, PLYs, APKs, vídeos e a coleção integral de capturas não foram incluídos devido ao volume. As figuras do TCC contêm as capturas selecionadas para a discussão. O dataset `poster` deve ser obtido da fonte indicada no notebook e nas referências do texto. A ausência dos arquivos volumosos limita a reprodução exata dos treinamentos e da análise visual orbital a partir apenas deste repositório.
