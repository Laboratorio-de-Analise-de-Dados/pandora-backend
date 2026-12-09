# Log de sessões — agent-metrics

Baseline = 5 tarefas recentes **antes** do refactor de AGENTS.md
modulares (e dos gates executáveis). Dados retroativos são aproximados
— `n/d` onde o dado não existia (contexto, gates, review).

Entradas pós-refactor: uma linha por tarefa, template em `TEMPLATE.md`.

## Baseline (pré-BE-52, retroativo)

| Data | Tarefa (card/PR) | Tipo | Apps tocados | CTX fim | Gates falhados | Review convenção | Redescoberta |
|---|---|---|---|---|---|---|---|
| 2026-09-25 | BE-36 preview de compensação ad-hoc (PR #121) | feature | `fcs_parser` (2), `analytics` (1), `docs` | n/d | gates não existiam | n/d | n/d |
| 2026-10-06 | BE-33 figuras de análise persistidas (PR #126) | feature | `analytics` (7), `fcs_parser` (3), `pandora` (1), `.env.example`, `docs` (2) | n/d | gates não existiam | n/d | n/d |
| 2026-10-06 | BE-39 bump segurança PyJWT/Django (PR #128) | security | `requirements.txt`, `docs` | n/d | gates não existiam | n/d | n/d |
| 2026-11-17 | fix alias `web` p/ juvia-worker em prod (PR #137) | fix/infra | `docker-compose.prod.yml`, `docs` | n/d | gates não existiam | n/d | n/d |
| 2026-11-17 | BE-46/47/48/49 leva feedback JLAB (PR #141) | feature | `fcs_parser` (7), `utils` (1), `docs` | n/d | gates não existiam | n/d | n/d |

## Pós-refactor (a preencher ao fim de cada tarefa)

| Data | Tarefa (card/PR) | Tipo | Apps tocados | CTX fim | Gates falhados | Review convenção | Redescoberta |
|---|---|---|---|---|---|---|---|
| 2026-12-08 | BE-52 agents-md-modulares (PR a abrir) | docs | `AGENTS.md`, `accounts`/`fcs_parser`/`analytics`/`utils` (só AGENTS.md), `docs/agent-metrics`, `docs/TRACKER.md`, `.devin/skills` | n/d | AST:0 | n/d | baixa |
| 2026-12-09 | BE-53 zerar baseline AST (PR a abrir) | refactor | `accounts` (3), `analytics` (3 + services/gates.py novo), `core/architecture_baseline.txt`, 3 AGENTS.md de app | n/d | AST:0 → baseline zerada; gates.sh: 1 warning (falso positivo senha de teste); xenon pegou CC=15 → refatorado | n/d | média |

## Detalhes

### 2026-12-09 — BE-53
- Primeiro sinal real do xenon: `delete_gates_batch` nasceu com CC=15 —
  refatorado em helpers (`_batch_targets`, `_assert_recursive_delete`,
  `_delete_targets`) até grade B. O warning gate cumpriu o papel.
- `accounts/tests.py` novo disparou o scan de segredos por
  `password="pass12345"` — falso positivo esperado de fixture (padrão já
  usado no arquivo todo). Ruído aceitável por enquanto; se repetir,
  pensar em allowlist de `*/tests.py`.
- Baseline regenerada zerada — `manage.py check --tag architecture`
  limpo pela 1ª vez desde o ADR-0033.

### 2026-12-08 — BE-52
- Observação: `test_mesmo_payload_reusa_cache` falhou na suíte cheia por
  poluir `uploads/cache/` (FileBasedCache em disco compartilhado entre
  runs/compose — teste assume cache frio). Passou isolado após limpar o
  dir → dívida: isolar cache de teste.
