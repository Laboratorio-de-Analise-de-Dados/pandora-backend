# ADR-0034 — Exclusão de gates é hard delete em `services/`, com snapshot append-only

- **Status:** Aceito
- **Data:** 2026-12-08
- **Contexto do código:** `analytics/models.py` (`GateModel`),
  `analytics/services/gates.py` (novo), `analytics/views.py`
  (`UpdateGateView.perform_destroy`, `DeleteGateBatchView.post`),
  `analytics/history.py`, `analytics/signals.py`, `core/checks.py`
  (ARCH003)

## Contexto

O ADR-0005 estabelece "a API nunca deleta": `DELETE` inativa
(`active=False`) e o registro permanece. `GateModel`, porém, não tem
campo `active` e faz hard delete em 4 pontos do backend
(`analytics/views.py:263`, `analytics/views.py:894`,
`analytics/history.py:625` e `:675`,
`analytics/services/branches.py:477`). A documentação de módulo dizia
"delete é sempre soft" — contradizendo o código — e os checks AST do
ADR-0033 congelaram os `.delete()` em views como dívida (ARCH003).

A pergunta era de fronteira: `GateModel` deveria migrar para
`active=False` como as demais entidades, ou o ADR-0005 nunca se aplicou
a ele?

## Decisão

O ADR-0005 vigora integralmente para **entidades de domínio, posse e
acesso** — `Membership`, `Experiment`, `FileData`, `Subsample`,
`AnalysisBranch`, `SocialAccount` — onde a existência do registro é o
próprio histórico (quem tinha acesso, qual arquivo existia).

`GateModel` e demais **objetos da árvore de análise mutável** seguem
regime próprio: a exclusão é **hard delete**, porque a rastreabilidade
e a reversão já vivem em `AnalysisRevision` append-only com snapshot
completo de subárvore (`gate_subtree_snapshots` + recriação via
`id_map`, ADR-0008). Condições obrigatórias da exclusão:

- acontece **exclusivamente em `services/`** — nunca em
  `views*.py`/`serializers.py` (ARCH003 continua fail);
- é precedida de **snapshot da subárvore** gravado em
  `AnalysisRevision` **na mesma `transaction.atomic()`** do delete;
- é seguida de **invalidação dos caches derivados**
  (`invalidate_density`), já que `signals.py` só cobre `post_save`.

Este ADR **complementa o ADR-0005, não o substitui**: ele delimita a
fronteira entre entidades arquiváveis (`active=False`) e objetos de
análise cuja "existência" é efêmera e cujo histórico é o log de
revisões.

## Alternativas consideradas

### A) Migrar `GateModel` para `active=False`

Descartada: exigiria tocar ~65 queries em `GateModel.objects`, repensar
constraints condicionais e os fluxos de revert/merge — alto risco de
vazamento de filtro (gate inativo aparecendo em análise) — sem ganho
de rastreabilidade, pois `AnalysisRevision` já cobre auditoria e
reversão com snapshots completos.

### B) Manter `.delete()` em views com baseline eterno

Descartada: view magra e lógica em `services/` são regras duras do
repo; a orquestração de snapshot/revisão/transação em view é exatamente
o que o ARCH003 existe para bloquear.

### C) Soft delete parcial (flag só para listagem)

Descartada: meio caminho da alternativa A — mesmo custo de filtro em
queries sem resolver nada que `AnalysisRevision` não resolva.

## Consequências

- Fronteira explícita: entidade nova de posse/acesso → ADR-0005;
  objeto novo de árvore de análise → este ADR.
- `analytics/services/gates.py` vira o único ponto de exclusão via API;
  a exclusão unitária ganha atomicidade (revisão + delete) e
  invalidação de densidade que não tinha.
- O revert continua dependendo de `AnalysisRevision` íntegro — snapshot
  antes do delete é contrato, não opcional; um delete sem snapshot
  quebra a reversibilidade silenciosamente.
- `post_delete` de `GateModel` segue sem signal — quem deletar fora de
  `services/gates.py` (shell, admin) perde revisão e invalidação;
  monitorar em review.
