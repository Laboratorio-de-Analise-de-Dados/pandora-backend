# AGENTS.md — analytics

Gates, estatísticas, density/heatmap, histórico/revisões, branches de
análise, compensação e a fila de jobs do Juvia.

## Modelo de domínio

- `GateModel` — gate sobre uma amostra (`file_data`); `copied_from` é a
  linhagem que liga a família de cópias propagadas (ADR-0003); nomes são
  hierárquicos (ADR-0007); `branch` ancora a linha de análise. Delete é
  **hard delete** (objeto de árvore de análise — exceção ao ADR-0005,
  ADR-0034): só acontece em `services/gates.py`, precedido de snapshot
  de subárvore em `AnalysisRevision` na mesma transação e seguido de
  `invalidate_density`.
- `AnalysisRevision` (+`AnalysisResult`) — histórico **append-only**
  (ADR-0008): cada operação grava revisão; revert é revisão nova, nunca
  update/delete.
- `AnalysisCheckpoint` — snapshot nomeado do estado (ADR-0017).
- `AnalysisBranch` — cópia materializada da árvore de gates (ADR-0020);
  fork/diff/merge em `services/branches.py` (mine/theirs/both, dry_run,
  revert em cadeia).
- `CompensationMatrix` — versionada por experimento (ADR-0018);
  controles são subsamples/amostras marcadas (ADR-0019, BE-26).
- `AnalysisFigure` — figuras persistidas (**estacionado**: rotas atrás
  de `ANALYSIS_FIGURES_ENABLED`, 503 quando off — ADR-0029, decisão
  2026-10).
- `AnalysisJob` — fila síncrona-consumida-pelo-Juvia (BE-27): claim via
  advisory lock Postgres (ADR-0027), complete/fail por rota interna.

## Escopo de propagação (`gate_scope.py`, ADR-0002)

- `scope`: `file` | `experiment` | `subsample`. `subsample` **recorta**
  a família, nunca amplia; sem subsample resolve para `file`
  (`effective_scope`).
- `copy_family_ids` percorre a cadeia `copied_from`; a propagação fica
  restrita à **mesma branch** e a amostras ativas — nunca cruza
  experimento nem branch.
- `ApplyGateView` é o ponto de propagação; create/update/delete em lote
  respeitam o mesmo escopo.

## Rotas internas (`views_internal.py`/`urls_internal.py`)

- `/internal/*` é consumido pelo **Juvia** (BE-27, juvia ADR-0002) —
  `InternalServiceView` de `utils/internal_auth.py`: Bearer
  `JUVIA_INTERNAL_TOKEN`, compare_digest, fail-closed.
- Essas rotas **não** usam queryset escopada de usuário — o escopo é
  resolvido por job/amostra; o nginx não publica `/internal/`
  (pandora-nginx).

## Convenções

- `gate_author.py`/`gate_filter.py` — montagem e filtro de gates;
  `history.py` — gravação de revisões; `signals.py` — efeitos
  colaterais de modelo.
- `tasks.py` (ex-Celery, síncrono): `load_fcs_data_from_file_data_model`,
  `calculate_cytometry_metrics`, `recalculate_gate_analysis`.
- Density/heatmap 2D vem de `utils/density.py` — cache quente
  versionado por `file_data` (`invalidate_density` ao mudar dados).
- Services: `branches.py`, `figures.py`, `jobs.py`, `gates.py`
  (exclusão de gates — único ponto de delete via API). Management
  command `cleanup_analysis_jobs`.

## ADRs relevantes

- `docs/adr/0001` + `0005` — a API nunca deleta (soft delete)
- `docs/adr/0002` — escopo explícito de propagação
- `docs/adr/0003` — linhagem de gates por `copied_from`
- `docs/adr/0007` — nomes hierárquicos de gates
- `docs/adr/0008` — histórico append-only de análise
- `docs/adr/0016` — gate não avaliável sem canal
- `docs/adr/0017` — checkpoints de análise
- `docs/adr/0018` — compensação versionada por experimento
- `docs/adr/0020` — branches como cópias materializadas
- `docs/adr/0029` — figuras persistidas (estacionado)
- `docs/adr/0030` — preview ad-hoc (servidor computa, cliente renderiza)
- `docs/adr/0034` — gates: hard delete com snapshot append-only
- `pandora-docs/adr/backend/0027` — advisory lock para claim de job
