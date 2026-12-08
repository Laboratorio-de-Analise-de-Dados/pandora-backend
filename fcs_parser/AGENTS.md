# AGENTS.md — fcs_parser

Upload chunked, parsing FCS, modelo de experimento/amostra, storage em
camadas, subsamples e tags.

## Modelo de domínio

- `ExperimentModel` — contêiner de análise; `ExperimentTypeModel` é
  vocabulário controlado (ADR-0023). Soft delete via `active=false`.
- `FileModel` — o **upload** (ZIP ou .fcs solto): `sha256` do blob,
  `total_chunks`/`received_chunks` (ArrayField — por isso a suíte exige
  Postgres), `status`/`error_info` por arquivo (BE-42: um upload falho
  não derruba o lote).
- `FileDataModel` — a **amostra** (um .fcs dentro do upload):
  - `source_path` = caminho relativo dentro do ZIP — a identidade real da
    amostra (dois `file_name` iguais em pastas diferentes são amostras
    distintas);
  - `content_guid` (keyword `guid` do header) = âncora lógica de
    cópia/derivação; `content_sha256` = dedup por amostra
    (ADR-0012/0006);
  - `data_set`/`fcs_path` = **legacy** — linhas novas usam Parquet;
  - `parquet_path` = cache regenerável; `last_accessed` alimenta a
    limpeza de Parquet frio;
  - `active=false` = freezer: sai de listagens/análises, dados intactos,
    reativável (ADR-0001/0005);
  - `control_type` = papel de controle da amostra (BE-26 — vocabulário
    mais rico que o do subsample: fmo/isotype/beads/biological).
- `SubsampleModel` — grupo de amostras: `source_path` do diretório que o
  originou no ZIP (vazio quando criado na UI); `control_type` +
  `control_channel` são o papel de **controle de compensação**
  (ADR-0019); `tags` do grupo são herdadas virtualmente pelas amostras
  (só `category="general"`). Inativar devolve as amostras a "sem
  subsample" — nada é deletado.
- `SampleTagModel`/`FileTagModel` — tags de contexto (BE-34), com
  herança calculada na leitura.

## Fluxos

- **Upload chunked** — dois pipelines:
  - experimento novo: `ExperimentInitView` → `UploadChunkView` →
    `ExperimentCompleteView`;
  - arquivo em experimento existente: `ExperimentFileInitView` →
    `ExperimentFileChunkView` → `ExperimentFileCompleteView`
    (multi-arquivo sequencial, BE-42).
  A extensão (.zip/.fcs) é validada pelo **nome** no init — única chance
  antes dos chunks (`utils/validators.py`).
- **Parse/processamento** — `services/process_fcs.py`,
  `process_experiment_file.py`: header → `headers` JSON, eventos →
  Parquet, `content_guid`/`sha256` na identidade.
- **Compensação** — views `ExperimentCompensation*` + `Embedded` moram
  aqui; a matriz versionada em si é do analytics (ADR-0018).
- **Derivação** — `ExperimentDeriveAnalysisView` +
  `services/derive_analysis.py`: snapshot entre experimentos com match
  por `content_guid`/`file_name` (ADR-0021).
- **Limpeza** — `tasks.py` (ex-Celery, síncrono):
  `cleanup_cold_parquet` (usa `last_accessed`), `cleanup_ephemeral_fcs`;
  management commands `cleanup_parquet`, `repair_source_path`.

## Storage em camadas (ADR-0004)

- **ZIP é a fonte da verdade (L0)** — nunca descartar; tudo regenera
  dele.
- `.fcs` extraído é **efêmero** — `fcs_path` só existe em dados legacy.
- **Parquet é cache (L2)** — regenerável do ZIP; cleanup é seguro.
- Cache quente de leitura é `FileBasedCache` em disco (não Redis) — ver
  `utils/density.py`.
- Reuso de blob por `sha256` é escopado a organização (ADR-0028).

## Permissões — fonte central

`permissions.py` deste app é **a** fonte de escopo do repo inteiro
(analytics importa daqui): leitura via `experiments_visible_to` /
`file_data_visible_to` / `uploads_visible_to`; escrita via
`can_edit_experiment`; mover via `can_move_experiment`. Todo lookup por
id passa por queryset escopada (ADR-0014).

## ADRs relevantes

- `pandora-docs/adr/backend/0004` — ZIP fonte de verdade, Parquet cache
- `pandora-docs/adr/backend/0014` — todo lookup via queryset escopada
- `pandora-docs/adr/backend/0027` — processamento vivo via advisory lock
- `pandora-docs/adr/backend/0028` — reuso de blob por hash escopado a org
- `docs/adr/0006` — identidade de amostra/subsample
- `docs/adr/0011` — API de arquivo magra
- `docs/adr/0012` — identidade de conteúdo (guid + sha256)
- `docs/adr/0013` — blob compartilhado entre experimentos
- `docs/adr/0015` — unicidade de título entre ativos
- `docs/adr/0019` — controles de compensação como subsamples
- `docs/adr/0021` — derivar análise entre experimentos (snapshot)
- `docs/adr/0023` — experiment-type como vocabulário controlado
- `docs/adr/0031` — faixa de eixo vem do instrumento
- `docs/adr/0032` — label de canal por arquivo

## Dívidas do módulo

- Validação manual de campo restante em `FileSubsampleView` — migrar
  para serializer quando tocar (ADR-0009).
- Processamento pesado roda na request; se passar a doer (timeout de
  upload/parse grande), a conversa é ADR novo, não workaround em view.
- Fluxo de reupload do mesmo arquivo (reativar × sobrescrever × criar
  nova) sem resolução única — BE-01 + ADR-0004.
- `guid` do header como sinal complementar de identidade — BE-09.
- Reuso de blob por `sha256` — ADR-0028 proposto (BE-32).
- Sem rotina de retenção física: amostras inativas e frias acumulam
  disco indefinidamente (ver comentário em `FileDataModel.active`).
