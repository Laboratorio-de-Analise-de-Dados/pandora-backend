#!/usr/bin/env python3
"""Diff-scoped quality gates for prose rules (stdlib only).

Checks loose comments, docstring/JSDoc positions, test-first presence,
cyclomatic complexity and nesting depth (hard), plus naming blocklist
and docstring prose warnings (warn). Exits 0 silently without a base ref.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from dataclasses import dataclass, field
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tokenize
from typing import Callable, Iterable, Mapping

PYTHON_EXTENSIONS = frozenset({".py"})
C_STYLE_EXTENSIONS = frozenset({
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mts",
    ".cts",
    ".mjs",
    ".cjs",
})

DEFAULT_PYTHON_PRAGMAS = (
    "# noqa",
    "# type:",
    "# fmt:",
    "# pragma:",
    "# ruff:",
    "# isort:",
    "# pylint",
)
DEFAULT_C_STYLE_PRAGMAS = (
    "// eslint-disable",
    "// @ts-",
    "/// <reference",
    "/* istanbul",
    "// prettier-ignore",
    "// vite",
)

PEP263_ENCODING_PATTERN = re.compile(r"coding[:=]\s*[-\w.]+")
HUNK_HEADER_PATTERN = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
BARREL_EXPORT_PATTERN = re.compile(
    r"^\s*(?:export\s+(?:\*|type\b|\{[^}]*\})\s*.*|import\s+type\b.*)$"
)
JS_TEST_FILENAME_PATTERN = re.compile(
    r"\.(?:test|spec)\.(?:[cm]?[jt]sx?)$"
)
PY_DEF_PATTERN = re.compile(r"\bdef\s+([A-Za-z_]\w*)\s*\(([^)]*)\)")
PY_CLASS_PATTERN = re.compile(r"\bclass\s+([A-Za-z_]\w*)")
PY_FOR_PATTERN = re.compile(r"\bfor\s+([^:]+?)\s+in\b")
PY_AS_PATTERN = re.compile(r"\bas\s+([A-Za-z_]\w*)")
PY_ASSIGN_PATTERN = re.compile(
    r"^\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*(?::[^=]+)?=(?!=)"
)
JS_VAR_PATTERN = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)")
JS_DESTRUCTURE_PATTERN = re.compile(
    r"\b(?:const|let|var)\s*[\{\[]([^\}\]]+)[\}\]]"
)
JS_FUNCTION_PATTERN = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)")
JS_PARAMS_PATTERN = re.compile(
    r"(?:\bfunction\s*[A-Za-z_$]*\s*|\b(?:async\s+)?)\(([^)]*)\)\s*(?::[^=>{]+)?(?:=>|\{)"
)
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_$][\w$]*$")
TS_CONTROL_START_PATTERN = re.compile(
    r"^(?:if|else|for|while|switch|try|catch|finally|do|return|throw|await|yield|break|continue|delete)\b"
)
TS_DECLARATION_START_PATTERN = re.compile(
    r"^(?:export|default|declare|abstract|async|function|class|interface|type|enum|const|let|var|namespace|public|private|protected|readonly|static|override|get|set|constructor)\b"
    r"|^[A-Za-z_$][\w$]*\s*[?(]"
)
TS_CONTROL_BLOCK_PATTERN = re.compile(
    r"^(?:if|else|for|while|switch|try|catch|finally|do)\b"
)
DOCSTRING_WHY_PATTERN = re.compile(
    r"\b(?:because|porque|so that|para evitar|workaround|instead of|otherwise|decided to|decidimos)\b",
    re.IGNORECASE,
)
DOCSTRING_HOW_PATTERN = re.compile(
    r"\b(?:iterates through|loops? over|passo\s+1|step\s+1)\b|\bfirst\b.*\bthen\b",
    re.IGNORECASE,
)
PY_CONTRACT_SECTION_PATTERN = re.compile(
    r"^(?:Args|Arguments|Parameters|Returns|Return|Raises|Yields|Attributes|Examples|Example)\s*:$"
)
JSDOC_TAG_PATTERN = re.compile(
    r"^@(?:param|returns?|throws|example|type|template|typedef|property|deprecated|see)\b"
)
PY_CONTROL_FLOW_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Match,
) + ((ast.TryStar,) if hasattr(ast, "TryStar") else ())
ALL_CHECKS = frozenset({
    "comments",
    "docstring-position",
    "test-first",
    "complexity",
    "max-nesting",
    "naming",
    "docstring-prose",
})
PRESET_CHECKS = {
    "pre-commit": frozenset({
        "comments",
        "docstring-position",
        "max-nesting",
        "naming",
        "docstring-prose",
    }),
}


@dataclass(frozen=True)
class Finding:
    """Single rule finding emitted by a diff check."""

    rule: str
    severity: str
    path: str
    line: int
    message: str
    identifier: str = ""


@dataclass
class DiffFile:
    """Parsed unified-diff hunks and line changes for one destination file."""

    path: str
    added_lines: list[tuple[int, str]] = field(default_factory=list)
    removed_lines: list[str] = field(default_factory=list)
    hunks: list[list[tuple[str, int, str]]] = field(default_factory=list)

    def new_added_lines(self) -> list[tuple[int, str]]:
        """Return added lines excluding rename-pure lines matching a removed line."""
        removed_counts = Counter(line.strip() for line in self.removed_lines)
        kept: list[tuple[int, str]] = []
        for line_number, content in self.added_lines:
            normalized = content.strip()
            if removed_counts[normalized] > 0:
                removed_counts[normalized] -= 1
                continue
            kept.append((line_number, content))
        return kept

    def new_added_line_numbers(self) -> set[int]:
        """Return line numbers of added lines that are not rename-pure."""
        return {line_number for line_number, _ in self.new_added_lines()}


def git_ref_exists(ref: str, cwd: str | None = None) -> bool:
    """Check whether git can resolve the given ref."""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", ref],
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError:
        return False
    return completed.returncode == 0


def resolve_base_ref(
    env: Mapping[str, str] | None = None,
    ref_exists: Callable[[str], bool] | None = None,
) -> str | None:
    """Resolve base ref in order: GATES_BASE_REF -> GITHUB_BASE_REF -> origin/main."""
    environ = os.environ if env is None else env
    exists = git_ref_exists if ref_exists is None else ref_exists
    candidates: list[str] = []

    gates_ref = environ.get("GATES_BASE_REF", "").strip()
    if gates_ref:
        candidates.append(gates_ref)

    github_ref = environ.get("GITHUB_BASE_REF", "").strip()
    if github_ref:
        candidates.append(github_ref)
        if not github_ref.startswith("origin/"):
            candidates.append(f"origin/{github_ref}")

    candidates.append("origin/main")

    for candidate in dict.fromkeys(candidates):
        if exists(candidate):
            return candidate
    return None


def _record_hunk_line(
    raw_line: str,
    current_file: DiffFile,
    current_hunk: list[tuple[str, int, str]],
    current_line: int,
) -> int:
    marker = raw_line[:1]
    content = raw_line[1:]
    if marker == "+":
        current_file.added_lines.append((current_line, content))
        current_hunk.append(("+", current_line, content))
        return current_line + 1
    if marker == "-":
        current_file.removed_lines.append(content)
        return current_line
    if marker == " ":
        current_hunk.append((" ", current_line, content))
        return current_line + 1
    return current_line


def _open_diff_file(target: str, parsed: dict[str, DiffFile]) -> DiffFile | None:
    if target == "/dev/null":
        return None
    rel_path = target[2:] if target.startswith("b/") else target
    return parsed.setdefault(rel_path, DiffFile(path=rel_path))


def parse_unified_diff(diff_text: str) -> dict[str, DiffFile]:
    """Parse unified git diff output into per-file hunks and line lists."""
    parsed: dict[str, DiffFile] = {}
    current_file: DiffFile | None = None
    current_hunk: list[tuple[str, int, str]] | None = None
    current_line = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git "):
            current_file = None
            current_hunk = None
        elif raw_line.startswith("+++ "):
            current_file = _open_diff_file(raw_line[4:].strip(), parsed)
            current_hunk = None
        elif current_file is None or raw_line.startswith("--- "):
            continue
        elif (hunk_match := HUNK_HEADER_PATTERN.match(raw_line)):
            current_line = int(hunk_match.group(1))
            current_hunk = []
            current_file.hunks.append(current_hunk)
        elif current_hunk is not None and not raw_line.startswith("\\"):
            current_line = _record_hunk_line(
                raw_line, current_file, current_hunk, current_line
            )

    return parsed


def _strip_comment_leader(comment_text: str) -> str:
    stripped = comment_text.strip()
    for leader in ("///", "//", "/*", "#"):
        if stripped.startswith(leader):
            return stripped[len(leader):].lstrip()
    return stripped


def is_allowed_pragma(comment_text: str, pragmas: Iterable[str]) -> bool:
    """Return True if comment_text matches any pragma prefix (with or without sigil)."""
    lowered_full = comment_text.strip().lower()
    lowered_body = _strip_comment_leader(comment_text).lower()
    for pragma in pragmas:
        token = pragma.strip().lower()
        if not token:
            continue
        if token.startswith(("#", "//", "/*")):
            if lowered_full.startswith(token):
                return True
        elif lowered_body.startswith(token):
            return True
    return False


def _find_python_comment(
    line: str,
    active_triple_quote: str | None,
) -> tuple[str | None, str | None]:
    """Scan a Python line for a `#` comment outside string literals and docstrings."""
    index = 0
    length = len(line)
    triple_quote = active_triple_quote
    in_single_quote: str | None = None

    while index < length:
        if triple_quote is not None:
            close_pos = line.find(triple_quote, index)
            if close_pos == -1:
                return None, triple_quote
            index = close_pos + 3
            triple_quote = None
            continue

        char = line[index]
        if in_single_quote is not None:
            if char == "\\":
                index += 2
                continue
            if char == in_single_quote:
                in_single_quote = None
            index += 1
            continue

        if line[index:index + 3] in ('"""', "'''"):
            triple_quote = line[index:index + 3]
            index += 3
            continue
        if char in ('"', "'"):
            in_single_quote = char
            index += 1
            continue
        if char == "#":
            return line[index:], None
        index += 1

    return None, triple_quote


def _scan_python_hunk(
    path: str,
    hunk: list[tuple[str, int, str]],
    new_line_numbers: set[int],
    pragmas: tuple[str, ...],
) -> list[Finding]:
    findings: list[Finding] = []
    triple_quote: str | None = None

    for marker, line_number, content in hunk:
        comment_text, triple_quote = _find_python_comment(content, triple_quote)
        if marker != "+" or line_number not in new_line_numbers or comment_text is None:
            continue
        if line_number == 1 and comment_text.startswith("#!"):
            continue
        if line_number <= 2 and PEP263_ENCODING_PATTERN.search(comment_text):
            continue
        if is_allowed_pragma(comment_text, pragmas):
            continue
        findings.append(Finding(
            rule="loose-comment",
            severity="hard",
            path=path,
            line=line_number,
            message=f"loose comment not allowed: {comment_text.strip()}",
        ))

    return findings


def _is_jsdoc_opener(line: str, position: int) -> bool:
    if not line.startswith("/**", position):
        return False
    return not line.startswith("/**/", position)


def _skip_quoted_literal(line: str, start_index: int) -> int:
    """Advance past a single-line quoted literal starting at start_index."""
    quote_char = line[start_index]
    index = start_index + 1
    length = len(line)
    while index < length:
        if line[index] == "\\":
            index += 2
            continue
        if line[index] == quote_char:
            return index + 1
        index += 1
    return length


def _find_c_style_comments(
    line: str,
    active_block: str | None,
) -> tuple[list[str], str | None]:
    """Scan a JS/TS line for `//` or non-JSDoc `/*` comments outside string literals."""
    found: list[str] = []
    index = 0
    length = len(line)
    block_mode = active_block

    while index < length:
        if block_mode is not None:
            close_pos = line.find("*/", index)
            if close_pos == -1:
                return found, block_mode
            index = close_pos + 2
            block_mode = None
        elif line[index] in ('"', "'", "`"):
            index = _skip_quoted_literal(line, index)
        elif line.startswith("//", index):
            found.append(line[index:])
            return found, None
        elif line.startswith("/*", index):
            if _is_jsdoc_opener(line, index):
                block_mode = "jsdoc"
                index += 3
                continue
            close_pos = line.find("*/", index + 2)
            if close_pos == -1:
                found.append(line[index:])
                return found, "loose-block"
            found.append(line[index:close_pos + 2])
            index = close_pos + 2
        else:
            index += 1

    return found, block_mode


def _scan_c_style_hunk(
    path: str,
    hunk: list[tuple[str, int, str]],
    new_line_numbers: set[int],
    pragmas: tuple[str, ...],
) -> list[Finding]:
    findings: list[Finding] = []
    block_mode: str | None = None

    for marker, line_number, content in hunk:
        comments, block_mode = _find_c_style_comments(content, block_mode)
        if marker != "+" or line_number not in new_line_numbers:
            continue
        for comment_text in comments:
            if is_allowed_pragma(comment_text, pragmas):
                continue
            findings.append(Finding(
                rule="loose-comment",
                severity="hard",
                path=path,
                line=line_number,
                message=f"loose comment not allowed: {comment_text.strip()}",
            ))

    return findings


def _is_exempt_python_comment(
    line_number: int,
    comment_text: str,
    pragmas: tuple[str, ...],
) -> bool:
    if line_number == 1 and comment_text.startswith("#!"):
        return True
    if line_number <= 2 and PEP263_ENCODING_PATTERN.search(comment_text):
        return True
    return is_allowed_pragma(comment_text, pragmas)


def _scan_python_source_comments(
    path: str,
    source: str,
    new_line_numbers: set[int],
    pragmas: tuple[str, ...],
) -> list[Finding]:
    findings: list[Finding] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return findings
    for tok_type, tok_string, start, _end, _line in tokens:
        if tok_type != tokenize.COMMENT or start[0] not in new_line_numbers:
            continue
        if _is_exempt_python_comment(start[0], tok_string, pragmas):
            continue
        findings.append(Finding(
            rule="loose-comment",
            severity="hard",
            path=path,
            line=start[0],
            message=f"loose comment not allowed: {tok_string.strip()}",
        ))
    return findings


def _scan_c_style_source_comments(
    path: str,
    source: str,
    new_line_numbers: set[int],
    pragmas: tuple[str, ...],
) -> list[Finding]:
    hunk = [("+", idx, line) for idx, line in enumerate(source.splitlines(), start=1)]
    return _scan_c_style_hunk(path, hunk, new_line_numbers, pragmas)


def _scan_diff_file_comments(
    diff_file: DiffFile,
    ext: str,
    new_lines: set[int],
    py_pragmas: tuple[str, ...],
    c_pragmas: tuple[str, ...],
    source: str | None,
) -> list[Finding]:
    if ext in PYTHON_EXTENSIONS:
        if source is not None:
            return _scan_python_source_comments(diff_file.path, source, new_lines, py_pragmas)
        findings: list[Finding] = []
        for hunk in diff_file.hunks:
            findings.extend(_scan_python_hunk(diff_file.path, hunk, new_lines, py_pragmas))
        return findings
    if ext in C_STYLE_EXTENSIONS:
        if source is not None:
            return _scan_c_style_source_comments(diff_file.path, source, new_lines, c_pragmas)
        findings = []
        for hunk in diff_file.hunks:
            findings.extend(_scan_c_style_hunk(diff_file.path, hunk, new_lines, c_pragmas))
        return findings
    return []


def check_loose_comments(
    diff_files: Mapping[str, DiffFile],
    extra_pragmas: Iterable[str] | None = None,
    sources: Mapping[str, str] | None = None,
    repo_root: str | None = None,
) -> list[Finding]:
    """Scan added lines of Python and JS/TS files for forbidden loose comments."""
    extras = tuple(extra_pragmas or ())
    py_pragmas = DEFAULT_PYTHON_PRAGMAS + extras
    c_pragmas = DEFAULT_C_STYLE_PRAGMAS + extras
    findings: list[Finding] = []

    for diff_file in diff_files.values():
        ext = os.path.splitext(diff_file.path)[1].lower()
        new_lines = diff_file.new_added_line_numbers()
        if not new_lines or (ext not in PYTHON_EXTENSIONS and ext not in C_STYLE_EXTENSIONS):
            continue
        source = _resolve_source_text(diff_file.path, sources, repo_root)
        findings.extend(_scan_diff_file_comments(
            diff_file, ext, new_lines, py_pragmas, c_pragmas, source
        ))

    return findings


def _is_line_comment_start(line: str, index: int, is_python: bool) -> bool:
    return (is_python and line[index] == "#") or (
        not is_python and line.startswith("//", index)
    )


def _strip_strings_and_comments(line: str, is_python: bool) -> str:
    """Replace string literals and trailing comments with spaces for identifier scanning."""
    chars: list[str] = []
    index = 0
    length = len(line)
    quotes = ('"', "'") if is_python else ('"', "'", "`")

    while index < length:
        if line[index] in quotes:
            next_index = _skip_quoted_literal(line, index)
            chars.append(" " * (next_index - index))
            index = next_index
        elif _is_line_comment_start(line, index, is_python):
            break
        elif not is_python and line.startswith("/*", index):
            close_pos = line.find("*/", index + 2)
            if close_pos == -1:
                break
            index = close_pos + 2
        else:
            chars.append(line[index])
            index += 1

    return "".join(chars)


def _extract_param_names(raw_params: str) -> list[str]:
    names: list[str] = []
    for chunk in raw_params.split(","):
        cleaned = chunk.strip().lstrip("*.")
        cleaned = cleaned.split("=", 1)[0].split(":", 1)[0].strip()
        cleaned = cleaned.rstrip("?")
        if cleaned and IDENTIFIER_PATTERN.match(cleaned) and cleaned not in ("self", "cls"):
            names.append(cleaned)
    return names


def _extract_python_declarations(code_line: str) -> list[str]:
    declared: list[str] = []
    for match in PY_DEF_PATTERN.finditer(code_line):
        declared.append(match.group(1))
        declared.extend(_extract_param_names(match.group(2)))
    for match in PY_CLASS_PATTERN.finditer(code_line):
        declared.append(match.group(1))
    for match in PY_FOR_PATTERN.finditer(code_line):
        for target in match.group(1).split(","):
            candidate = target.strip(" ()")
            if IDENTIFIER_PATTERN.match(candidate):
                declared.append(candidate)
    for match in PY_AS_PATTERN.finditer(code_line):
        declared.append(match.group(1))
    assign_match = PY_ASSIGN_PATTERN.match(code_line)
    if assign_match:
        for target in assign_match.group(1).split(","):
            candidate = target.strip()
            if IDENTIFIER_PATTERN.match(candidate):
                declared.append(candidate)
    return declared


def _extract_js_declarations(code_line: str) -> list[str]:
    declared: list[str] = []
    for match in JS_VAR_PATTERN.finditer(code_line):
        declared.append(match.group(1))
    for match in JS_DESTRUCTURE_PATTERN.finditer(code_line):
        for piece in match.group(1).split(","):
            alias = piece.split(":", 1)[-1].split("=", 1)[0].strip().lstrip(".")
            if IDENTIFIER_PATTERN.match(alias):
                declared.append(alias)
    for match in JS_FUNCTION_PATTERN.finditer(code_line):
        declared.append(match.group(1))
    for match in JS_PARAMS_PATTERN.finditer(code_line):
        declared.extend(_extract_param_names(match.group(1)))
    return declared


def check_naming_blocklist(
    diff_files: Mapping[str, DiffFile],
    blocklist: Iterable[str],
) -> list[Finding]:
    """Emit warn-only findings when added declarations match naming_blocklist."""
    blocked = frozenset(name.strip() for name in blocklist if name.strip())
    if not blocked:
        return []

    findings: list[Finding] = []
    for diff_file in diff_files.values():
        ext = os.path.splitext(diff_file.path)[1].lower()
        if ext not in PYTHON_EXTENSIONS and ext not in C_STYLE_EXTENSIONS:
            continue
        is_python = ext in PYTHON_EXTENSIONS
        for line_number, content in diff_file.new_added_lines():
            sanitized = _strip_strings_and_comments(content, is_python)
            declared = (
                _extract_python_declarations(sanitized)
                if is_python
                else _extract_js_declarations(sanitized)
            )
            for name in dict.fromkeys(declared):
                if name in blocked:
                    findings.append(Finding(
                        rule="naming-blocklist",
                        severity="warn",
                        path=diff_file.path,
                        line=line_number,
                        identifier=name,
                        message=f"vague identifier '{name}' — prefer a domain-specific name",
                    ))

    return findings


def is_test_file(path: str) -> bool:
    """Return True if path follows standard Python or JS/TS test naming."""
    normalized = path.replace("\\", "/")
    basename = os.path.basename(normalized)
    if basename == "tests.py":
        return True
    if basename.startswith("test_") and basename.endswith(".py"):
        return True
    if basename.endswith("_test.py"):
        return True
    if JS_TEST_FILENAME_PATTERN.search(basename):
        return True
    parts = normalized.split("/")
    ext = os.path.splitext(basename)[1].lower()
    if "__tests__" in parts and ext in C_STYLE_EXTENSIONS:
        return True
    return False


def is_declarative_exempt(diff_file: DiffFile) -> bool:
    """Return True if diff_file is non-code or purely declarative (exempt from test-first)."""
    normalized = diff_file.path.replace("\\", "/")
    parts = normalized.split("/")
    basename = os.path.basename(normalized)
    ext = os.path.splitext(basename)[1].lower()

    if ext not in PYTHON_EXTENSIONS and ext not in C_STYLE_EXTENSIONS:
        return True
    if "migrations" in parts:
        return True
    if basename in ("conftest.py", "types.ts") or basename.endswith(".d.ts"):
        return True
    new_lines = [content for _, content in diff_file.new_added_lines()]
    non_blank = [line for line in new_lines if line.strip()]
    if basename == "__init__.py":
        return len(non_blank) == 0
    if basename in ("index.ts", "index.tsx", "index.js"):
        return all(BARREL_EXPORT_PATTERN.match(line) for line in non_blank)
    return False


def _is_under_code_dirs(path: str, code_dirs: tuple[str, ...]) -> bool:
    normalized = path.replace("\\", "/").lstrip("./")
    for directory in code_dirs:
        if normalized == directory or normalized.startswith(f"{directory}/"):
            return True
    return False


def check_test_in_diff(
    diff_files: Mapping[str, DiffFile],
    code_dirs: Iterable[str],
) -> list[Finding]:
    """Require at least one test file in the diff when code_dirs have non-exempt edits."""
    normalized_dirs = tuple(
        directory.replace("\\", "/").strip("/")
        for directory in code_dirs
        if directory.strip("/")
    )
    if not normalized_dirs:
        return []

    if any(is_test_file(path) for path in diff_files):
        return []

    requiring_tests = [
        diff_file.path
        for diff_file in diff_files.values()
        if _is_under_code_dirs(diff_file.path, normalized_dirs)
        and not is_test_file(diff_file.path)
        and bool(diff_file.new_added_lines())
        and not is_declarative_exempt(diff_file)
    ]
    if not requiring_tests:
        return []

    summary = ", ".join(requiring_tests[:5])
    return [Finding(
        rule="test-first",
        severity="hard",
        path=requiring_tests[0],
        line=1,
        message=f"code_dirs touched without any test file in diff: {summary}",
    )]


def _match_diff_path(
    reported_path: str,
    diff_files: Mapping[str, DiffFile],
    repo_root: str | None,
) -> str | None:
    normalized = reported_path.replace("\\", "/")
    if normalized in diff_files:
        return normalized
    if repo_root:
        relative = os.path.relpath(reported_path, repo_root).replace("\\", "/")
        if relative in diff_files:
            return relative
    return None


def _range_intersects_lines(start: int, end: int, line_numbers: set[int]) -> bool:
    return any(start <= line_no <= end for line_no in line_numbers)


def parse_radon_violations(
    radon_json_text: str,
    diff_files: Mapping[str, DiffFile],
    complexity_max: int = 10,
    repo_root: str | None = None,
) -> list[Finding]:
    """Cross radon `cc -j` blocks with diff hunks and emit hard complexity findings."""
    if not radon_json_text.strip():
        return []
    payload = json.loads(radon_json_text)
    findings: list[Finding] = []

    for reported_path, blocks in payload.items():
        if not isinstance(blocks, list):
            continue
        rel_path = _match_diff_path(reported_path, diff_files, repo_root)
        if rel_path is None:
            continue
        added_numbers = diff_files[rel_path].new_added_line_numbers()
        for block in blocks:
            if block.get("type") == "class":
                continue
            complexity = int(block.get("complexity", 0))
            if complexity <= complexity_max:
                continue
            start = int(block.get("lineno", 0))
            end = int(block.get("endline", start))
            if _range_intersects_lines(start, end, added_numbers):
                name = block.get("name", "<unknown>")
                findings.append(Finding(
                    rule="complexity",
                    severity="hard",
                    path=rel_path,
                    line=start,
                    message=(
                        f"function '{name}' has complexity {complexity} "
                        f"(max {complexity_max})"
                    ),
                ))

    return findings


def parse_eslint_violations(
    eslint_json_text: str,
    diff_files: Mapping[str, DiffFile],
    repo_root: str | None = None,
) -> list[Finding]:
    """Cross eslint `--format json` complexity violations with diff hunks."""
    if not eslint_json_text.strip():
        return []
    entries = json.loads(eslint_json_text)
    findings: list[Finding] = []

    for entry in entries:
        reported_path = entry.get("filePath", "")
        rel_path = _match_diff_path(reported_path, diff_files, repo_root)
        if rel_path is None:
            continue
        added_numbers = diff_files[rel_path].new_added_line_numbers()
        for entry_msg in entry.get("messages", []):
            if entry_msg.get("ruleId") != "complexity":
                continue
            start = int(entry_msg.get("line", 0))
            end = int(entry_msg.get("endLine", start))
            if _range_intersects_lines(start, end, added_numbers):
                findings.append(Finding(
                    rule="complexity",
                    severity="hard",
                    path=rel_path,
                    line=start,
                    message=entry_msg.get("message", "complexity exceeds max"),
                ))

    return findings


def _strip_yaml_comment(raw_line: str) -> str:
    quote_char: str | None = None
    for index, char in enumerate(raw_line):
        if quote_char is not None:
            if char == quote_char:
                quote_char = None
            continue
        if char in ('"', "'"):
            quote_char = char
            continue
        if char == "#":
            return raw_line[:index].rstrip()
    return raw_line.rstrip()


def _parse_yaml_scalar(raw_value: str):
    if raw_value.startswith("[") and raw_value.endswith("]"):
        inner = raw_value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip("'\"") for item in inner.split(",") if item.strip()]
    unquoted = raw_value.strip("'\"")
    if unquoted.lower() in ("true", "false"):
        return unquoted.lower() == "true"
    if unquoted.isdigit():
        return int(unquoted)
    return unquoted


def _apply_gates_config_line(
    stripped: str,
    settings: dict[str, object],
    active_list_key: str | None,
) -> str | None:
    if stripped.startswith("- ") and active_list_key is not None:
        settings[active_list_key].append(stripped[2:].strip().strip("'\""))
        return active_list_key
    key, sep, raw_val = stripped.partition(":")
    if not sep:
        return active_list_key
    key = key.strip()
    raw_val = raw_val.strip()
    if raw_val == "":
        settings[key] = []
        return key
    settings[key] = _parse_yaml_scalar(raw_val)
    return None


def _resolve_source_text(
    path: str,
    sources: Mapping[str, str] | None,
    repo_root: str | None,
) -> str | None:
    if sources is not None and path in sources:
        return sources[path]
    full_path = os.path.join(repo_root, path) if repo_root else path
    if os.path.isfile(full_path):
        with open(full_path, encoding="utf-8") as handle:
            return handle.read()
    return None


def _is_str_expr(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _collect_python_docstring_nodes(tree: ast.AST) -> list[ast.Expr]:
    valid_nodes: list[ast.Expr] = []
    owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, owners) and node.body and _is_str_expr(node.body[0]):
            valid_nodes.append(node.body[0])
    return valid_nodes


def _find_python_detached_docstrings(
    path: str,
    source: str,
    added_numbers: set[int],
) -> list[Finding]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    valid_ids = {id(node) for node in _collect_python_docstring_nodes(tree)}
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not _is_str_expr(node) or id(node) in valid_ids:
            continue
        start = node.lineno
        end = getattr(node, "end_lineno", start)
        if _range_intersects_lines(start, end, added_numbers):
            findings.append(Finding(
                rule="docstring-position",
                severity="hard",
                path=path,
                line=start,
                message="bare string literal inside body is not a valid docstring",
            ))
    return findings


def _next_meaningful_line_after(source: str, offset: int) -> str:
    for raw_line in source[offset:].splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("@") or stripped.startswith("//"):
            continue
        return stripped
    return ""


def _is_jsdoc_attached(source: str, close_offset: int, start_line: int, start_col: int) -> bool:
    next_line = _next_meaningful_line_after(source, close_offset)
    if start_line == 1 and start_col == 0 and next_line:
        return True
    if not next_line or TS_CONTROL_START_PATTERN.match(next_line):
        return False
    return bool(TS_DECLARATION_START_PATTERN.match(next_line))


def _extract_c_style_jsdocs(source: str) -> list[tuple[int, int, str, bool]]:
    """Extract (start_line, end_line, raw_body, attached_to_decl) for JSDoc blocks."""
    results: list[tuple[int, int, str, bool]] = []
    index = 0
    length = len(source)
    line_no = 1
    line_start = 0

    while index < length:
        char = source[index]
        if char == "\n":
            line_no += 1
            line_start = index + 1
            index += 1
        elif char in ('"', "'", "`"):
            next_idx = _skip_source_string(source, index)
            line_no += source.count("\n", index, next_idx)
            index = next_idx
        elif source.startswith("//", index):
            newline = source.find("\n", index)
            index = length if newline == -1 else newline
        elif source.startswith("/*", index):
            close = source.find("*/", index + 2)
            end_idx = length if close == -1 else close + 2
            end_line = line_no + source.count("\n", index, end_idx)
            if _is_jsdoc_opener(source, index):
                body = source[index + 3:end_idx - 2 if close != -1 else end_idx]
                attached = _is_jsdoc_attached(source, end_idx, line_no, index - line_start)
                results.append((line_no, end_line, body, attached))
            line_no = end_line
            index = end_idx
        else:
            index += 1

    return results


def _skip_source_string(source: str, start_index: int) -> int:
    quote = source[start_index]
    index = start_index + 1
    length = len(source)
    while index < length:
        if source[index] == "\\":
            index += 2
            continue
        if source[index] == quote:
            return index + 1
        index += 1
    return length


def check_docstring_positions(
    diff_files: Mapping[str, DiffFile],
    sources: Mapping[str, str] | None = None,
    repo_root: str | None = None,
) -> list[Finding]:
    """Fail hard on bare Python string statements or detached JS/TS JSDoc on diff lines."""
    findings: list[Finding] = []
    for diff_file in diff_files.values():
        added_numbers = diff_file.new_added_line_numbers()
        if not added_numbers:
            continue
        ext = os.path.splitext(diff_file.path)[1].lower()
        source = _resolve_source_text(diff_file.path, sources, repo_root)
        if source is None:
            continue
        if ext in PYTHON_EXTENSIONS:
            findings.extend(_find_python_detached_docstrings(diff_file.path, source, added_numbers))
        elif ext in C_STYLE_EXTENSIONS:
            for start, end, _body, attached in _extract_c_style_jsdocs(source):
                if not attached and _range_intersects_lines(start, end, added_numbers):
                    findings.append(Finding(
                        rule="docstring-position",
                        severity="hard",
                        path=diff_file.path,
                        line=start,
                        message="JSDoc block is not attached to a declaration",
                    ))
    return findings


def _clean_jsdoc_body(raw_body: str) -> str:
    cleaned_lines = []
    for line in raw_body.splitlines():
        stripped = line.strip()
        if stripped.startswith("*"):
            stripped = stripped[1:].lstrip()
        cleaned_lines.append(stripped)
    return "\n".join(cleaned_lines)


def _count_free_prose_lines(body_text: str) -> int:
    count = 0
    in_py_section = False
    in_jsdoc_tag = False
    section_indent = 0

    for raw_line in body_text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            in_jsdoc_tag = False
            continue
        indent = len(raw_line) - len(raw_line.lstrip())
        if JSDOC_TAG_PATTERN.match(stripped):
            in_jsdoc_tag = True
            continue
        if PY_CONTRACT_SECTION_PATTERN.match(stripped):
            in_py_section = True
            section_indent = indent
            continue
        if in_py_section and indent > section_indent:
            continue
        in_py_section = False
        if not in_jsdoc_tag:
            count += 1
    return count


def _inspect_docstring_prose(body_text: str, max_prose_lines: int) -> str | None:
    if DOCSTRING_WHY_PATTERN.search(body_text):
        return "docstring explains 'why' — move product decisions to PRD or architecture decisions to ADR"
    if DOCSTRING_HOW_PATTERN.search(body_text):
        return "docstring narrates 'how' — document only the contract and let the code show how"
    prose_lines = _count_free_prose_lines(body_text)
    if prose_lines > max_prose_lines:
        return (
            f"docstring has {prose_lines} free-prose lines (max {max_prose_lines}) "
            "— document only the contract"
        )
    return None


def _collect_valid_docstrings_for_file(path: str, source: str) -> list[tuple[int, int, str]]:
    ext = os.path.splitext(path)[1].lower()
    if ext in PYTHON_EXTENSIONS:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []
        return [
            (node.lineno, getattr(node, "end_lineno", node.lineno), node.value.value)
            for node in _collect_python_docstring_nodes(tree)
        ]
    if ext in C_STYLE_EXTENSIONS:
        return [
            (start, end, _clean_jsdoc_body(body))
            for start, end, body, attached in _extract_c_style_jsdocs(source)
            if attached
        ]
    return []


def check_docstring_prose(
    diff_files: Mapping[str, DiffFile],
    sources: Mapping[str, str] | None = None,
    repo_root: str | None = None,
    max_prose_lines: int = 6,
) -> list[Finding]:
    """Emit permanent warn-only findings for why/how prose in diff-touched docstrings."""
    findings: list[Finding] = []
    for diff_file in diff_files.values():
        added_numbers = diff_file.new_added_line_numbers()
        if not added_numbers:
            continue
        source = _resolve_source_text(diff_file.path, sources, repo_root)
        if source is None:
            continue
        for start, end, body_text in _collect_valid_docstrings_for_file(diff_file.path, source):
            if not _range_intersects_lines(start, end, added_numbers):
                continue
            reason = _inspect_docstring_prose(body_text, max_prose_lines)
            if reason:
                findings.append(Finding(
                    rule="docstring-prose",
                    severity="warn",
                    path=diff_file.path,
                    line=start,
                    message=reason,
                ))
    return findings


def _walk_python_nesting(
    stmts: list[ast.stmt],
    current_depth: int,
    max_nesting: int,
    added_numbers: set[int],
    path: str,
    findings: list[Finding],
) -> None:
    for node in stmts:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _walk_python_nesting(node.body, 0, max_nesting, added_numbers, path, findings)
        elif isinstance(node, ast.ClassDef):
            _walk_python_nesting(node.body, 0, max_nesting, added_numbers, path, findings)
        elif isinstance(node, PY_CONTROL_FLOW_NODES):
            _visit_python_control_node(
                node, current_depth + 1, max_nesting, added_numbers, path, findings
            )


def _visit_python_control_node(
    node: ast.stmt,
    depth: int,
    max_nesting: int,
    added_numbers: set[int],
    path: str,
    findings: list[Finding],
) -> None:
    end_line = getattr(node, "end_lineno", node.lineno)
    if depth > max_nesting and _range_intersects_lines(node.lineno, end_line, added_numbers):
        findings.append(Finding(
            rule="max-nesting",
            severity="hard",
            path=path,
            line=node.lineno,
            message=f"control-flow nesting depth {depth} exceeds max {max_nesting}",
        ))
    if isinstance(node, ast.If):
        _walk_python_nesting(node.body, depth, max_nesting, added_numbers, path, findings)
        if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
            _visit_python_control_node(
                node.orelse[0], depth, max_nesting, added_numbers, path, findings
            )
        else:
            _walk_python_nesting(node.orelse, depth, max_nesting, added_numbers, path, findings)
        return
    for child_list in _python_control_child_blocks(node):
        _walk_python_nesting(child_list, depth, max_nesting, added_numbers, path, findings)


def _python_control_child_blocks(node: ast.stmt) -> list[list[ast.stmt]]:
    blocks: list[list[ast.stmt]] = []
    for attr in ("body", "orelse", "finalbody"):
        child = getattr(node, attr, None)
        if isinstance(child, list):
            blocks.append(child)
    for exc_handler in getattr(node, "handlers", []):
        blocks.append(exc_handler.body)
    for match_case in getattr(node, "cases", []):
        blocks.append(match_case.body)
    return blocks


def _find_python_nesting_violations(
    path: str,
    source: str,
    max_nesting: int,
    added_numbers: set[int],
) -> list[Finding]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    findings: list[Finding] = []
    _walk_python_nesting(tree.body, 0, max_nesting, added_numbers, path, findings)
    return findings


def _strip_c_style_for_nesting(source: str) -> str:
    """Replace comments and string literals with spaces while preserving newlines."""
    chars: list[str] = []
    index = 0
    length = len(source)
    while index < length:
        char = source[index]
        if char in ('"', "'", "`"):
            end_idx = _skip_source_string(source, index)
            chars.append("\n" * source.count("\n", index, end_idx))
            index = end_idx
        elif source.startswith("//", index):
            newline = source.find("\n", index)
            index = length if newline == -1 else newline
        elif source.startswith("/*", index):
            close = source.find("*/", index + 2)
            end_idx = length if close == -1 else close + 2
            chars.append("\n" * source.count("\n", index, end_idx))
            index = end_idx
        else:
            chars.append(char)
            index += 1
    return "".join(chars)


def _close_c_style_block(
    brace_stack: list[tuple[bool, int, int]],
    close_line: int,
    max_nesting: int,
    added_numbers: set[int],
    path: str,
    findings: list[Finding],
) -> int:
    if not brace_stack:
        return 0
    was_control, open_line, block_depth = brace_stack.pop()
    if not was_control:
        return 0
    if block_depth > max_nesting and _range_intersects_lines(open_line, close_line, added_numbers):
        findings.append(Finding(
            rule="max-nesting",
            severity="hard",
            path=path,
            line=open_line,
            message=f"control-flow nesting depth {block_depth} exceeds max {max_nesting}",
        ))
    return -1


def _find_c_style_nesting_violations(
    path: str,
    source: str,
    max_nesting: int,
    added_numbers: set[int],
) -> list[Finding]:
    sanitized = _strip_c_style_for_nesting(source)
    brace_stack: list[tuple[bool, int, int]] = []
    control_depth = 0
    statement_chars: list[str] = []
    line_no = 1
    findings: list[Finding] = []

    for char in sanitized:
        if char == "\n":
            line_no += 1
            statement_chars.append(" ")
        elif char == ";":
            statement_chars.clear()
        elif char == "{":
            is_control = bool(TS_CONTROL_BLOCK_PATTERN.match("".join(statement_chars).strip()))
            statement_chars.clear()
            control_depth += int(is_control)
            brace_stack.append((is_control, line_no, control_depth))
        elif char == "}":
            statement_chars.clear()
            control_depth += _close_c_style_block(
                brace_stack, line_no, max_nesting, added_numbers, path, findings
            )
        else:
            statement_chars.append(char)

    return findings


def check_max_nesting(
    diff_files: Mapping[str, DiffFile],
    max_nesting: int = 4,
    sources: Mapping[str, str] | None = None,
    repo_root: str | None = None,
) -> list[Finding]:
    """Fail hard when diff-touched lines exceed max control-flow nesting depth."""
    findings: list[Finding] = []
    for diff_file in diff_files.values():
        added_numbers = diff_file.new_added_line_numbers()
        if not added_numbers:
            continue
        ext = os.path.splitext(diff_file.path)[1].lower()
        source = _resolve_source_text(diff_file.path, sources, repo_root)
        if source is None:
            continue
        if ext in PYTHON_EXTENSIONS:
            findings.extend(_find_python_nesting_violations(
                diff_file.path, source, max_nesting, added_numbers
            ))
        elif ext in C_STYLE_EXTENSIONS:
            findings.extend(_find_c_style_nesting_violations(
                diff_file.path, source, max_nesting, added_numbers
            ))
    return findings


def load_gates_config(config_path: str | None) -> dict[str, object]:
    """Load the `gates:` section from .agents/config.yml with kit defaults."""
    settings: dict[str, object] = {
        "complexity_max": 10,
        "max_nesting": 4,
        "naming_blocklist": [],
        "comment_scan": True,
        "pragma_allowlist": [],
        "docstring_prose_warn": True,
        "docstring_max_prose_lines": 6,
        "test_first": True,
        "code_dirs": [],
        "pre_commit": False,
    }
    if not config_path or not os.path.isfile(config_path):
        return settings

    in_gates = False
    active_list_key: str | None = None
    with open(config_path, encoding="utf-8") as handle:
        for raw_line in handle:
            cleaned = _strip_yaml_comment(raw_line)
            if not cleaned.strip():
                continue
            indent = len(cleaned) - len(cleaned.lstrip())
            stripped = cleaned.strip()
            if indent == 0:
                in_gates = stripped == "gates:"
                active_list_key = None
            elif in_gates:
                active_list_key = _apply_gates_config_line(
                    stripped, settings, active_list_key
                )

    return settings


def _existing_changed_files(
    diff_files: Mapping[str, DiffFile],
    extensions: frozenset[str],
    repo_root: str,
) -> list[str]:
    return [
        path for path, diff_file in diff_files.items()
        if os.path.splitext(path)[1].lower() in extensions
        and diff_file.new_added_lines()
        and os.path.isfile(os.path.join(repo_root, path))
    ]


def _collect_radon_findings(
    diff_files: Mapping[str, DiffFile],
    complexity_max: int,
    repo_root: str,
    radon_json_path: str | None,
) -> list[Finding]:
    if radon_json_path:
        with open(radon_json_path, encoding="utf-8") as handle:
            return parse_radon_violations(
                handle.read(), diff_files, complexity_max, repo_root
            )
    py_files = _existing_changed_files(diff_files, PYTHON_EXTENSIONS, repo_root)
    radon_bin = shutil.which("radon")
    if not py_files or not radon_bin:
        return []
    completed = subprocess.run(
        [radon_bin, "cc", "-j", *py_files],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    return parse_radon_violations(
        completed.stdout, diff_files, complexity_max, repo_root
    )


def _collect_eslint_findings(
    diff_files: Mapping[str, DiffFile],
    repo_root: str,
    eslint_json_path: str | None,
) -> list[Finding]:
    if eslint_json_path:
        with open(eslint_json_path, encoding="utf-8") as handle:
            return parse_eslint_violations(handle.read(), diff_files, repo_root)
    ts_files = _existing_changed_files(diff_files, C_STYLE_EXTENSIONS, repo_root)
    eslint_bin = shutil.which("eslint")
    if not ts_files or not eslint_bin:
        return []
    completed = subprocess.run(
        [eslint_bin, "--format", "json", *ts_files],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    return parse_eslint_violations(completed.stdout, diff_files, repo_root)


def _run_tool_complexity(
    diff_files: Mapping[str, DiffFile],
    complexity_max: int,
    repo_root: str,
    radon_json_path: str | None,
    eslint_json_path: str | None,
) -> list[Finding]:
    return (
        _collect_radon_findings(diff_files, complexity_max, repo_root, radon_json_path)
        + _collect_eslint_findings(diff_files, repo_root, eslint_json_path)
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Diff-scoped quality gates for prose rules (stdlib only)."
    )
    parser.add_argument(
        "--config",
        default=".agents/config.yml",
        help="Path to .agents/config.yml manifest (default: .agents/config.yml).",
    )
    parser.add_argument(
        "--base-ref",
        default=None,
        help="Explicit git base ref; overrides GATES_BASE_REF/GITHUB_BASE_REF/origin/main.",
    )
    parser.add_argument(
        "--staged",
        action="store_true",
        help="Scan staged index diff (`git diff --cached`) and staged blobs (`git show :<path>`).",
    )
    parser.add_argument(
        "--mode",
        choices=("all", "hard", "warn"),
        default="all",
        help="Channel mode: hard (blocking rules), warn (advisory rules, always exits 0), or all.",
    )
    parser.add_argument(
        "--checks",
        default=None,
        help="Comma-separated rule subset (comments,docstring-position,test-first,complexity,max-nesting,naming,docstring-prose).",
    )
    parser.add_argument(
        "--preset",
        choices=("pre-commit",),
        default=None,
        help="Named rule preset (pre-commit runs instant stdlib hard checks + advisory warns).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "github"),
        default="text",
        help="Output format: plain text (default) or GitHub Actions annotations.",
    )
    parser.add_argument(
        "--code-dirs",
        default=None,
        help="Comma-separated code directories overriding gates.code_dirs.",
    )
    parser.add_argument(
        "--naming-blocklist",
        default=None,
        help="Comma-separated blocked identifiers overriding gates.naming_blocklist.",
    )
    parser.add_argument(
        "--complexity-max",
        type=int,
        default=None,
        help="Maximum cyclomatic complexity overriding gates.complexity_max.",
    )
    parser.add_argument(
        "--max-nesting",
        type=int,
        default=None,
        help="Maximum control-flow nesting depth overriding gates.max_nesting.",
    )
    parser.add_argument(
        "--diff-file",
        default=None,
        help="Read unified diff from file (or '-' for stdin) instead of running git diff.",
    )
    parser.add_argument(
        "--radon-json",
        default=None,
        help="Precomputed `radon cc -j` JSON output file.",
    )
    parser.add_argument(
        "--eslint-json",
        default=None,
        help="Precomputed `eslint --format json` JSON output file.",
    )
    return parser


def _load_git_staged_diff() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "diff", "--cached"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    return completed.stdout if completed.returncode == 0 else None


def _load_git_staged_blob(path: str) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "show", f":{path}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    return completed.stdout if completed.returncode == 0 else None


def _build_staged_sources(
    diff_files: Mapping[str, DiffFile],
    source_loader: Callable[[str], str | None],
) -> dict[str, str]:
    loaded: dict[str, str] = {}
    for path in diff_files:
        blob = source_loader(path)
        if blob is not None:
            loaded[path] = blob
    return loaded


def _load_diff_text(
    args: argparse.Namespace,
    env: Mapping[str, str] | None,
    ref_exists: Callable[[str], bool] | None,
    staged_diff_loader: Callable[[], str | None] | None = None,
) -> str | None:
    if args.diff_file == "-":
        return sys.stdin.read()
    if args.diff_file:
        with open(args.diff_file, encoding="utf-8") as handle:
            return handle.read()
    if args.staged:
        loader = _load_git_staged_diff if staged_diff_loader is None else staged_diff_loader
        diff_text = loader()
        return diff_text if diff_text else None

    base_ref = args.base_ref or resolve_base_ref(env=env, ref_exists=ref_exists)
    if not base_ref:
        return None
    completed = subprocess.run(
        ["git", "diff", f"{base_ref}...HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        return None
    return completed.stdout


def format_finding(finding: Finding, output_format: str = "text") -> str:
    """Format a Finding as plain text or a GitHub Actions workflow annotation."""
    if output_format == "github":
        level = "warning" if finding.severity == "warn" else "error"
        escaped = (
            finding.message.replace("%", "%25")
            .replace("\r", "%0D")
            .replace("\n", "%0A")
        )
        return (
            f"::{level} file={finding.path},line={finding.line},"
            f"title={finding.rule}::{escaped}"
        )
    prefix = "WARN" if finding.severity == "warn" else "FAIL"
    return f"[{prefix}] ({finding.rule}) {finding.path}:{finding.line}: {finding.message}"


def _resolve_selected_checks(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
) -> frozenset[str]:
    if args.checks is not None:
        requested = [item.strip() for item in args.checks.split(",") if item.strip()]
        unknown = sorted(name for name in requested if name not in ALL_CHECKS)
        if unknown:
            parser.error(f"unknown check(s): {', '.join(unknown)}")
        return frozenset(requested)
    if args.preset:
        return PRESET_CHECKS[args.preset]
    return ALL_CHECKS


def _split_csv_override(raw_value: str | None, fallback: list[str]) -> list[str]:
    if raw_value is None:
        return list(fallback)
    return [item.strip() for item in raw_value.split(",") if item.strip()]


def _collect_hard_findings(
    diff_files: Mapping[str, DiffFile],
    settings: Mapping[str, object],
    selected_checks: frozenset[str],
    code_dirs: list[str],
    complexity_max: int,
    max_nesting: int,
    radon_json_path: str | None,
    eslint_json_path: str | None,
    sources: Mapping[str, str] | None = None,
) -> list[Finding]:
    repo_root = os.getcwd()
    findings: list[Finding] = []
    if settings.get("comment_scan", True):
        if "comments" in selected_checks:
            findings.extend(check_loose_comments(
                diff_files,
                extra_pragmas=list(settings.get("pragma_allowlist", [])),
                sources=sources,
                repo_root=repo_root,
            ))
        if "docstring-position" in selected_checks:
            findings.extend(check_docstring_positions(
                diff_files, sources=sources, repo_root=repo_root
            ))
    if "test-first" in selected_checks and settings.get("test_first", True):
        findings.extend(check_test_in_diff(diff_files, code_dirs=code_dirs))
    if "max-nesting" in selected_checks:
        findings.extend(check_max_nesting(
            diff_files, max_nesting=max_nesting, sources=sources, repo_root=repo_root
        ))
    if "complexity" in selected_checks:
        findings.extend(_run_tool_complexity(
            diff_files=diff_files,
            complexity_max=complexity_max,
            repo_root=repo_root,
            radon_json_path=radon_json_path,
            eslint_json_path=eslint_json_path,
        ))
    return findings


def _collect_warn_findings(
    diff_files: Mapping[str, DiffFile],
    settings: Mapping[str, object],
    selected_checks: frozenset[str],
    naming_blocklist: list[str],
    sources: Mapping[str, str] | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    if "naming" in selected_checks:
        findings.extend(check_naming_blocklist(diff_files, blocklist=naming_blocklist))
    if "docstring-prose" in selected_checks and settings.get("docstring_prose_warn", True):
        max_prose_lines = int(settings.get("docstring_max_prose_lines", 6))
        findings.extend(check_docstring_prose(
            diff_files,
            sources=sources,
            repo_root=os.getcwd(),
            max_prose_lines=max_prose_lines,
        ))
    return findings


def _resolve_int_override(
    cli_value: int | None,
    settings: Mapping[str, object],
    key: str,
    default: int,
) -> int:
    return cli_value if cli_value is not None else int(settings.get(key, default))


def _resolve_staged_sources(
    args: argparse.Namespace,
    diff_files: Mapping[str, DiffFile],
    staged_source_loader: Callable[[str], str | None] | None,
) -> dict[str, str] | None:
    if not args.staged or args.diff_file:
        return None
    loader = _load_git_staged_blob if staged_source_loader is None else staged_source_loader
    return _build_staged_sources(diff_files, loader)


def run_cli(
    argv: list[str] | None = None,
    env: Mapping[str, str] | None = None,
    ref_exists: Callable[[str], bool] | None = None,
    staged_diff_loader: Callable[[], str | None] | None = None,
    staged_source_loader: Callable[[str], str | None] | None = None,
) -> int:
    """Execute diff checks from CLI arguments and return process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    selected_checks = _resolve_selected_checks(parser, args)
    diff_text = _load_diff_text(
        args, env=env, ref_exists=ref_exists, staged_diff_loader=staged_diff_loader
    )
    if diff_text is None:
        return 0

    settings = load_gates_config(args.config)
    code_dirs = _split_csv_override(args.code_dirs, settings.get("code_dirs", []))
    naming_blocklist = _split_csv_override(
        args.naming_blocklist, settings.get("naming_blocklist", [])
    )
    complexity_max = _resolve_int_override(args.complexity_max, settings, "complexity_max", 10)
    max_nesting = _resolve_int_override(args.max_nesting, settings, "max_nesting", 4)

    diff_files = parse_unified_diff(diff_text)
    sources = _resolve_staged_sources(args, diff_files, staged_source_loader)
    findings: list[Finding] = []

    if args.mode in ("all", "hard"):
        findings.extend(_collect_hard_findings(
            diff_files,
            settings,
            selected_checks,
            code_dirs,
            complexity_max,
            max_nesting,
            args.radon_json,
            args.eslint_json,
            sources=sources,
        ))
    if args.mode in ("all", "warn"):
        findings.extend(_collect_warn_findings(
            diff_files, settings, selected_checks, naming_blocklist, sources=sources
        ))

    for finding in findings:
        print(format_finding(finding, args.output_format))

    return 1 if any(finding.severity == "hard" for finding in findings) else 0


if __name__ == "__main__":
    sys.exit(run_cli())
