#!/usr/bin/env bash
# Quality gates warning-only (ADR-0033, BE-51).
#
# Reporta — nunca bloqueia: exit 0 sempre, achados saem como WARNING.
# Promoção a fail é decisão manual depois de observar ruído.
#
# Gates:
#   1. coverage do diff >= 80% (diff-cover sobre coverage.xml; considera
#      commits da branch — rode após commitar para ver o diff real)
#   2. complexidade <= B nos arquivos .py alterados (xenon/radon;
#      merge-base → worktree, inclui mudanças não commitadas)
#   3. scan de segredos nas linhas adicionadas pelo diff (idem)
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
    for candidate in origin/main main; do
        if git rev-parse --verify --quiet "$candidate" >/dev/null 2>&1; then
            BASE_REF="$candidate"
            break
        fi
    done
fi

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

echo "=== Gate 1/3: coverage do diff (>= 80% vs ${BASE_REF:-?}) ==="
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
echo "=== Gate 2/3: complexidade (xenon <= B) nos arquivos alterados ==="
if [ -n "$CHANGED_PY" ]; then
    # xenon: CC <= 10 (grade B) por função nos arquivos tocados pelo diff.
    if ! echo "$CHANGED_PY" | PYTHONWARNINGS=ignore xargs xenon --max-absolute B --max-modules B --max-average A; then
        warn "função(ões) alterada(s) com complexidade acima de B"
    fi
else
    echo "nenhum arquivo .py alterado vs ${BASE_REF:-?}"
fi

echo ""
echo "=== Gate 3/3: scan de segredos no diff ==="
if [ -n "$MERGE_BASE" ]; then
    # Linhas adicionadas pelo diff (exceto headers de arquivo).
    ADDED=$(git diff -U0 "$MERGE_BASE" 2>/dev/null | grep -E '^\+' | grep -vE '^\+\+\+')
    SECRET_HITS=$(echo "$ADDED" | grep -nEi \
        -e 'AKIA[0-9A-Z]{16}' \
        -e 'BEGIN [A-Z ]*PRIVATE KEY' \
        -e '(secret|password|passwd|api_?key|access_?key|auth_?token|token)[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"']{8,}["'"'"']' \
        -e 'xox[baprs]-[0-9A-Za-z-]+' \
        -e 'gh[pousr]_[0-9A-Za-z]{20,}' \
        -e 'sk-[0-9A-Za-z]{20,}' \
        -e 'eyJ[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{10,}')
    if [ -n "$SECRET_HITS" ]; then
        echo "$SECRET_HITS"
        warn "padrão(ões) de segredo no diff — confira se não é credencial real"
    else
        echo "nenhum padrão de segredo encontrado"
    fi
fi

echo ""
echo "=== Gates concluídos: ${WARNINGS} warning(s) — exit 0 (warning-only, ADR-0033) ==="
exit 0
