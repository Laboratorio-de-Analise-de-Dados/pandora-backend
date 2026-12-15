# ADR-0036 — Regras de prosa viram diff-checks zero-new dentro do `manage.py check`

- **Status:** Aceito
- **Data:** 2026-12-11
- **Contexto do código:** `core/checks.py`, `core/tests.py`,
  `scripts/diff_checks.py` (vendored), `scripts/gates.sh`,
  `.agents/config.yml`, `Dockerfile`
- **Complementa ADR-0033** (não substitui: o baseline congelado segue
  para ARCH001–003)

## Contexto

O ADR-0033 escolheu **baseline congelado** como modelo de enforcement:
os checks AST medem a base inteira e só falham em violação nova,
porque a dívida legada já violava as regras. As regras de escrita
formalizadas pelo kit (SPEC-002/004: comentário solto, docstring fora
de posição, test-first, complexidade ≤10, aninhamento ≤4, naming,
prosa why/how em docstring) chegam com um medidor diferente —
`diff_checks.py` mede **apenas as linhas `+` do diff**, o que torna a
violação zero-new por construção: dívida legada fora do diff nunca é
cobrada e baseline não é necessário.

Resta decidir onde essas regras rodam. `manage.py check` já é o canal
hard aprovado no BE-51 — mas também roda em ambientes sem `.git`
(Dockerfile `makemigrations --check`, produção, entrypoint do
compose), onde nenhum diff existe.

## Decisão

Regras de prosa viram **diff-checks zero-new** executados por um novo
check registrado com tag `architecture` em `core/checks.py`, que
invoca `python scripts/diff_checks.py --mode hard` via `subprocess` —
o canal hard continua sendo `manage.py check`, e o enforcement sobe
de graça onde ele já roda (CI, local, qualquer comando).

Dois modelos de enforcement passam a coexistir por classe de regra:

- **Baseline congelado** — regras AST ARCH001–003, que medem a base
  inteira (ADR-0033, inalterado).
- **Zero-new no diff** — regras de prosa/estrutura, que só cobram o
  que o diff adiciona.

Restrições obrigatórias:

- **No-op silencioso sem base ref** — sem `GATES_BASE_REF`/
  `GITHUB_BASE_REF`/`origin/main`, o check sai cedo sem emitir
  erro nem warning; `manage.py check` nunca quebra por ausência de
  `.git` (imagem Docker, produção).
- **Canal warn separado** — naming blocklist e prosa why/how em
  docstring rodam só em `diff_checks.py --mode warn` chamado por
  `scripts/gates.sh`, que permanece warn-only (ADR-0033). Nada do modo
  hard é duplicado lá.
- **Rename/move puro é isento** — linha `+` idêntica a `-` no mesmo
  arquivo não conta como nova.

## Alternativas consideradas

### A) Estender o baseline congelado às novas regras

A baseline existe porque a dívida legada violava as regras medidas na
base toda. Para regras medidas no diff, baseline é máquina sem função:
o diff já delimita "novo". Congelar violações de prosa num arquivo
versionado só inflaria a dívida rastreada e esconderia o que o
zero-new resolve de graça.

### B) Step separado no CI + comando local

`python scripts/diff_checks.py --mode hard` como step próprio no
`ci.yml` funciona, mas perde o "sobe de graça": fora do CI dependeria
do agente/dev lembrar de um comando novo — o mesmo problema da prosa
que motivou o ADR-0033.

### C) Modo hard dentro de `scripts/gates.sh`

Contradiz a decisão warn-only do ADR-0033 (reporta, nunca bloqueia) e
misturaria os dois canais: o hard mora no `manage.py check`, o warn
no `gates.sh`.

### D) Importar `diff_checks.py` como módulo em `core/`

Acopla um arquivo vendored do kit (que pode ser re-sincronizado) ao
app Django e exigiria sys.path hack ou cópia. Subprocess mantém o
script autocontido e substituível — o check só traduz exit code e
output para `Error`s.

## Consequências

- Regras novas nascem **hard sem período de observação** — deliberado:
  já existem como prosa e o zero-new garante que só código novo é
  cobrado. Se `test_first` provar ruído em mudança doc-only dentro de
  `code_dirs`, rebaixar é decisão futura.
- `manage.py check` passa a depender de subprocess + git quando há
  repo — latência pequena e contornável; sem `.git` o custo é zero
  (saída cedo).
- `scripts/diff_checks.py` é artefato vendored do kit: atualizações
  chegam via sync do `agent-setup`, não por edição local — divergência
  local vira drift a vigiar no review.
- A convivência baseline + zero-new precisa ficar legível: a regra de
  bolso é "mede a base toda → baseline; mede o diff → zero-new".
