#!/usr/bin/env bash
# Quality gates warning-only (ADR-0033, BE-51).
#
# Reporta — nunca bloqueia: exit 0 sempre, achados saem como WARNING.
# Promoção a fail é decisão manual depois de observar ruído.
#
# Gates:
#   1. coverage do diff >= 80% (diff-cover sobre coverage.xml; considera
#      commits da branch — rode após commitar para ver o diff real)
#   2. complexidade <= B (CC <= 10) apenas nas funções/métodos tocados
#      pelo diff (radon; merge-base → worktree, inclui mudanças locais)
#   3. scan de segredos nas linhas adicionadas pelo diff com arquivo:linha
#      reais (idem)
#   4. diff-checks canal warn (naming blocklist + prosa why/how em
#      docstring) — o canal hard mora no `manage.py check` (ADR-0036)
#
# Uso:
#   scripts/gates.sh                        # usa coverage.xml se existir
#   GATES_RUN_COVERAGE=1 scripts/gates.sh   # roda a suíte sob coverage antes
#   GATES_BASE_REF=upstream/main scripts/gates.sh

set -u
cd "$(dirname "$0")/.."
# ferramentas podem estar só no venv local (dev) ou no PATH (CI/container)
[ -d venv/bin ] && PATH="$PWD/venv/bin:$PATH"

WARNINGS=0
warn() {
    WARNINGS=$((WARNINGS + 1))
    echo "⚠️  WARNING: $*"
}

BASE_REF="${GATES_BASE_REF:-}"
if [ -z "$BASE_REF" ]; then
    CANDIDATES=()
    [ -n "${GITHUB_BASE_REF:-}" ] && CANDIDATES+=("origin/${GITHUB_BASE_REF}")
    CANDIDATES+=(origin/main main)
    for candidate in "${CANDIDATES[@]}"; do
        if git rev-parse --verify --quiet "$candidate" >/dev/null 2>&1; then
            BASE_REF="$candidate"
            break
        fi
    done
fi

PYTHON_BIN="python3"
command -v python >/dev/null 2>&1 && PYTHON_BIN="python"

MERGE_BASE=""
CHANGED_PY=""
if [ -n "$BASE_REF" ]; then
    MERGE_BASE=$(git merge-base "$BASE_REF" HEAD 2>/dev/null)
    [ -z "$MERGE_BASE" ] && MERGE_BASE="$BASE_REF"
    # worktree vs merge-base: cobre commits da branch + mudanças locais.
    CHANGED_PY=$(git diff --name-only "$MERGE_BASE" -- '*.py' 2>/dev/null \
        | while read -r f; do [ -f "$f" ] && echo "$f"; done)
else
    warn "base ref não encontrada (origin/main/main) — gates de diff pulados"
fi

echo "=== Gate 1/4: coverage do diff (>= 80% vs ${BASE_REF:-?}) ==="
if [ "${GATES_RUN_COVERAGE:-0}" = "1" ]; then
    echo "rodando suíte sob coverage (GATES_RUN_COVERAGE=1)..."
    coverage run manage.py test --noinput && coverage xml
fi
if [ -f coverage.xml ] && [ -n "$BASE_REF" ]; then
    if ! diff-cover coverage.xml --compare-branch "$BASE_REF" --fail-under 80; then
        warn "coverage do diff abaixo de 80%"
    fi
elif [ ! -f coverage.xml ]; then
    echo "coverage.xml ausente — gere com:"
    echo "  coverage run manage.py test && coverage xml"
    echo "(ou GATES_RUN_COVERAGE=1 scripts/gates.sh)"
fi

echo ""
echo "=== Gate 2/4: complexidade (CC <= 10 / grade B) nas funções alteradas ==="
if [ -n "$CHANGED_PY" ]; then
    # Mede apenas funções/métodos cujas linhas tocam o diff (evita falso
    # positivo de funções legadas intocadas em arquivos grandes).
    if ! "$PYTHON_BIN" - "$MERGE_BASE" <<'PY'
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from radon.complexity import cc_rank, cc_visit

merge_base = sys.argv[1]
diff = subprocess.check_output(
    ["git", "diff", "-U0", merge_base, "--", "*.py"],
    text=True,
    errors="replace",
)

changed_lines = defaultdict(set)
current_file = None
hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

for line in diff.splitlines():
    if line.startswith("+++ b/"):
        current_file = line[6:]
    elif line.startswith("@@ ") and current_file:
        m = hunk_re.match(line)
        if m:
            start = int(m.group(1))
            count = int(m.group(2)) if m.group(2) is not None else 1
            if count > 0:
                changed_lines[current_file].update(range(start, start + count))

hits = []
for relpath, lines in sorted(changed_lines.items()):
    path = Path(relpath)
    if not path.is_file():
        continue
    try:
        blocks = cc_visit(path.read_text(encoding="utf-8"))
    except SyntaxError:
        continue
    for block in blocks:
        if getattr(block, "letter", "") not in ("F", "M"):
            continue
        if not any(ln in lines for ln in range(block.lineno, block.endline + 1)):
            continue
        if block.complexity > 10:
            qualname = (
                f"{block.classname}.{block.name}"
                if getattr(block, "classname", None)
                else block.name
            )
            hits.append(
                f"{relpath}:{block.lineno} {qualname} — "
                f"CC={block.complexity} (grade {cc_rank(block.complexity)} > B)"
            )

if hits:
    print("\n".join(hits))
    sys.exit(1)
print("nenhuma função alterada acima de grade B (CC <= 10)")
PY
    then
        warn "função(ões) alterada(s) com complexidade acima de B"
    fi
else
    echo "nenhum arquivo .py alterado vs ${BASE_REF:-?}"
fi

echo ""
echo "=== Gate 3/4: scan de segredos no diff ==="
if [ -n "$MERGE_BASE" ]; then
    if ! "$PYTHON_BIN" - "$MERGE_BASE" <<'PY'
import re
import subprocess
import sys

merge_base = sys.argv[1]
diff = subprocess.check_output(
    ["git", "diff", "-U0", merge_base],
    text=True,
    errors="replace",
)

patterns = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"AKIA[0-9A-Z]{16}",
        r"BEGIN [A-Z ]*PRIVATE KEY",
        r"""(secret|password|passwd|api_?key|access_?key|auth_?token|token)\s*[:=]\s*['"][^'"]{8,}['"]""",
        r"xox[baprs]-[0-9A-Za-z-]+",
        r"gh[pousr]_[0-9A-Za-z]{20,}",
        r"sk-[0-9A-Za-z]{20,}",
        r"eyJ[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{10,}",
    )
]

hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
current_file = None
lineno = 0
hits = []

for line in diff.splitlines():
    if line.startswith("+++ b/"):
        current_file = line[6:]
    elif line.startswith("+++ /dev/null"):
        current_file = None
    elif line.startswith("@@ "):
        m = hunk_re.match(line)
        lineno = int(m.group(1)) if m else 0
    elif line.startswith("+") and not line.startswith("+++") and current_file:
        text = line[1:]
        if any(p.search(text) for p in patterns):
            snippet = text.strip()
            if len(snippet) > 120:
                snippet = snippet[:117] + "..."
            hits.append(f"{current_file}:{lineno}: {snippet}")
        lineno += 1

if hits:
    print("\n".join(hits))
    sys.exit(1)
print("nenhum padrão de segredo encontrado")
PY
    then
        warn "padrão(ões) de segredo no diff — confira se não é credencial real"
    fi
fi

echo ""
echo "=== Gate 4/4: diff-checks canal warn (naming, prosa em docstring) ==="
if [ -n "$BASE_REF" ]; then
    if ! "$PYTHON_BIN" scripts/diff_checks.py --mode warn; then
        warn "diff-checks warn reportou achados (naming/docstring-prose)"
    fi
else
    echo "sem base ref — diff-checks warn pulado"
fi

echo ""
echo "=== Gates concluídos: ${WARNINGS} warning(s) — exit 0 (warning-only, ADR-0033) ==="
exit 0
