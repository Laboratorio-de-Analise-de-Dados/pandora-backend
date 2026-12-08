"""Quality gates de arquitetura como Django system checks (ADR-0033, BE-51).

Regras AST sobre `views*.py` e `serializers.py` dos apps do projeto:

- ARCH001 — view sem `permission_classes` (permissão explícita é regra dura)
- ARCH002 — `Model.objects.get(...)` cru em view — lookup via queryset
  escopada + `get_object_or_404` (ADR-0014)
- ARCH003 — `.delete()` fora de services/admin — a API nunca deleta,
  soft delete `active=False` (ADR-0001/0005)

A dívida legada fica congelada em `architecture_baseline.txt`
(`relpath|qualname|RULE` por linha); o check falha só em violação nova.
Regenerar: `python manage.py generate_architecture_baseline` — regerar o
baseline escondendo violação nova é anti-padrão (ver ADR-0033).
"""

import ast
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.checks import Error, Warning, register

TAG = "architecture"

SERIALIZER_FILE = "serializers.py"

# Bases fora do escopo do AST (utils/, libs) que já declaram
# `permission_classes` na própria classe — herdar delas satisfaz ARCH001.
TRUSTED_PERMISSION_BASES = frozenset({"InternalServiceView"})

RULES = {
    "ARCH001": (
        "core.E001",
        "view sem `permission_classes` — permissão explícita é regra dura "
        "(AGENTS.md; escopo em ADR-0014)",
    ),
    "ARCH002": (
        "core.E002",
        "lookup cru `Model.objects.get()` em view — use queryset escopada + "
        "get_object_or_404 (ADR-0014)",
    ),
    "ARCH003": (
        "core.E003",
        "`.delete()` fora de services/admin — a API nunca deleta, use soft "
        "delete `active=False` (ADR-0001/0005)",
    ),
}

BASELINE_FILE = Path(__file__).with_name("architecture_baseline.txt")


@dataclass(frozen=True)
class Violation:
    rule: str
    path: str
    qualname: str
    lineno: int

    @property
    def key(self):
        return f"{self.path}|{self.qualname}|{self.rule}"

    def check_error(self):
        check_id, rule_msg = RULES[self.rule]
        return Error(
            f"{self.path}:{self.lineno} {self.qualname}: {rule_msg}",
            hint="Detalhes: `python manage.py architecture_report` gera relatório HTML.",
            obj=self.rule,
            id=check_id,
        )


def is_scanned_name(name):
    return (name.startswith("views") and name.endswith(".py")) or (
        name == SERIALIZER_FILE
    )


def _base_name(base):
    if isinstance(base, ast.Attribute):
        return base.attr
    if isinstance(base, ast.Name):
        return base.id
    return ""


def _decorator_name(dec):
    target = dec.func if isinstance(dec, ast.Call) else dec
    return _base_name(target)


def _declares_permission(cls):
    for stmt in cls.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if any(
                isinstance(t, ast.Name) and t.id == "permission_classes"
                for t in targets
            ):
                return True
    return False


def _is_view(cls, classes, seen=None):
    seen = seen or set()
    for base in cls.bases:
        name = _base_name(base)
        if name.endswith(("View", "ViewSet")) or name in TRUSTED_PERMISSION_BASES:
            return True
        if name in classes and name not in seen:
            seen.add(name)
            if _is_view(classes[name][0], classes, seen):
                return True
    return False


def _permission_chain_ok(cls, classes):
    stack, seen = [cls], set()
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if _declares_permission(node):
            return True
        for base in node.bases:
            name = _base_name(base)
            if name in TRUSTED_PERMISSION_BASES:
                return True
            if name in classes:
                stack.append(classes[name][0])
    return False


def _has_objects_receiver(call):
    """`X.objects.get(...)`, incluindo cadeias `objects.filter(...).get()`."""
    node = call.func.value
    while True:
        if isinstance(node, ast.Attribute):
            if node.attr == "objects":
                return True
            node = node.value
        elif isinstance(node, ast.Call):
            node = node.func
        else:
            return False


class _Scanner(ast.NodeVisitor):
    def __init__(self, is_view_file, relpath):
        self.is_view_file = is_view_file
        self.relpath = relpath
        self.scope = []
        self.classes = {}  # nome -> (ClassDef, qualname)
        self.calls = []  # (rule, qualname, lineno)

    @property
    def qualname(self):
        return ".".join(self.scope) or "<module>"

    def visit_ClassDef(self, node):
        self.classes[node.name] = (
            node,
            self.qualname + "." + node.name if self.scope else node.name,
        )
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def _visit_function(self, node):
        self.scope.append(node.name)
        if self.is_view_file:
            decs = {_decorator_name(d) for d in node.decorator_list}
            if "api_view" in decs and "permission_classes" not in decs:
                self.calls.append(("ARCH001", self.qualname, node.lineno))
        self.generic_visit(node)
        self.scope.pop()

    visit_FunctionDef = _visit_function
    visit_AsyncFunctionDef = _visit_function

    def visit_Call(self, node):
        func = node.func
        if isinstance(func, ast.Attribute):
            if func.attr == "delete":
                self.calls.append(("ARCH003", self.qualname, node.lineno))
            elif (
                func.attr == "get" and self.is_view_file and _has_objects_receiver(node)
            ):
                self.calls.append(("ARCH002", self.qualname, node.lineno))
        self.generic_visit(node)


def _relpath(path):
    try:
        return str(path.resolve().relative_to(Path(settings.BASE_DIR).resolve()))
    except ValueError:
        return str(path)


def scan_file(path):
    """Violations de um arquivo; [] para nomes fora do escopo."""
    path = Path(path)
    name = path.name
    if not is_scanned_name(name):
        return []
    is_view_file = name != SERIALIZER_FILE
    tree = ast.parse(path.read_text(), filename=str(path))
    scanner = _Scanner(is_view_file, _relpath(path))
    scanner.visit(tree)

    violations = [
        Violation(rule, scanner.relpath, qualname, lineno)
        for rule, qualname, lineno in scanner.calls
    ]
    for cls, qualname in scanner.classes.values():
        if _is_view(cls, scanner.classes) and not _permission_chain_ok(
            cls, scanner.classes
        ):
            violations.append(
                Violation("ARCH001", scanner.relpath, qualname, cls.lineno)
            )
    return violations


def iter_scanned_files():
    base = Path(settings.BASE_DIR).resolve()
    for config in apps.get_app_configs():
        app_path = Path(config.path).resolve()
        if (
            not app_path.is_relative_to(base)
            or "site-packages" in app_path.parts
            or config.name == "core"
        ):
            continue
        files = sorted(app_path.glob("views*.py"))
        serializers = app_path / SERIALIZER_FILE
        if serializers.exists():
            files.append(serializers)
        yield from files


def scan_codebase():
    violations = []
    for path in iter_scanned_files():
        violations.extend(scan_file(path))
    return violations


def load_baseline(path=None):
    entries = Counter()
    baseline = Path(path) if path else BASELINE_FILE
    if not baseline.exists():
        return entries
    for line in baseline.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            entries[line] += 1
    return entries


def filter_baseline(violations, baseline):
    remaining = Counter(baseline)
    new_violations = []
    for violation in violations:
        if remaining.get(violation.key, 0):
            remaining[violation.key] -= 1
        else:
            new_violations.append(violation)
    return new_violations


def find_stale_baseline(violations, baseline):
    remaining = Counter(baseline)
    for violation in violations:
        if remaining.get(violation.key, 0):
            remaining[violation.key] -= 1
    return sorted((key, count) for key, count in remaining.items() if count > 0)


def stale_baseline_warnings(stale_entries):
    return [
        Warning(
            f"entrada obsoleta no baseline: {key} ({count}x) — dívida já paga",
            hint="Regere o baseline com `python manage.py generate_architecture_baseline` para travar o ganho.",
            obj="BASELINE",
            id="core.W001",
        )
        for key, count in stale_entries
    ]


@register(TAG)
def architecture_checks(app_configs, **kwargs):
    violations = scan_codebase()
    baseline = load_baseline()
    new_violations = filter_baseline(violations, baseline)
    stale_entries = find_stale_baseline(violations, baseline)
    return [v.check_error() for v in new_violations] + stale_baseline_warnings(
        stale_entries
    )
