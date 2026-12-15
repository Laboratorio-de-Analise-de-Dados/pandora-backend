# AGENTS.md — core

Quality gates de arquitetura como Django system checks (tag
`architecture`). App criado porque system check precisa de app pra se
registrar — `utils/` é pacote, não app (ADR-0033).

## Dois modelos de enforcement convivem

- **Baseline congelado** (ADR-0033) — regras AST ARCH001–003 sobre
  `views*.py`/`serializers.py` dos apps: view sem `permission_classes`,
  `objects.get()` cru em view, `.delete()` fora de services/admin.
  Medem a base inteira; `architecture_baseline.txt`
  (`relpath|qualname|RULE` por linha) congela a dívida legada e o check
  só falha em violação nova.
- **Zero-new no diff** (ADR-0036) — regras de prosa/estrutura
  (comentário solto, docstring fora de posição, test-first em
  `code_dirs`, CC > 10, aninhamento > 4) medidas só nas linhas `+` do
  diff por `scripts/diff_checks.py` (vendored do kit, stdlib-only).
  Linha `+` idêntica a `-` no mesmo arquivo = rename/move, isenta.
  Sem baseline: a própria medição é escopada ao diff.

## Mapa

- `checks.py` — `scan_file`/`scan_codebase` (AST), `load_baseline`/
  `filter_baseline`/`find_stale_baseline`, e os dois checks
  registrados: `architecture_checks` (baseline) e `diff_gate_checks`
  (subprocess `--mode hard` → `core.E004` por `[FAIL]`; exit ≠ 0 sem
  findings vira `core.W002`).
- `report.py` + `management/commands/architecture_report.py` —
  relatório HTML das violações (`manage.py architecture_report`,
  `--open` abre no browser); roda com `requires_system_checks = []`.
- `management/commands/generate_architecture_baseline.py` — regera o
  baseline. **Anti-padrão:** regerar pra esconder violação nova — o
  diff do baseline é revisado em PR.
- `tests.py` — SimpleTestCase: AST sintético em tmpdir + o check de
  diff exercitando o script vendored real via `--diff-file`.

## Convenções

- **No-op silencioso sem base ref** — `diff_gate_checks` resolve
  `GATES_BASE_REF`/`GITHUB_BASE_REF`/`origin/main` antes do subprocess;
  sem `.git` (Dockerfile `makemigrations --check`, produção) sai cedo
  sem erro nem warning. Nunca deixe `manage.py check` depender de git.
- Config dos diff-checks mora em `.agents/config.yml` (`gates:`) —
  `code_dirs`, `complexity_max`, `max_nesting`, `naming_blocklist`
  (sem `data`: payload legítimo em serializer), `pragma_allowlist`.
- `scripts/diff_checks.py` é **vendored inalterado** — update = copiar
  a versão nova do template do kit (`agents-setup`), nunca editar e
  nunca passar o `black` nele (a formatação do template é a referência).
- Canal warn (naming, prosa why/how em docstring) roda em
  `scripts/gates.sh` (`--mode warn`, exit 0) — reporta, nunca bloqueia;
  promoção a fail é decisão manual futura.
- `core/` está em `code_dirs` — código de gate também é test-first:
  tocar `checks.py`/`report.py` exige teste no mesmo diff.
- Novo check hard = registrar com `@register("architecture")` em
  `checks.py` — sobe de graça onde `manage.py check` já roda (CI,
  Dockerfile); não criar step novo no CI.
