"""Relatório HTML das violações de arquitetura (BE-51, ADR-0033).

O `architecture_baseline.txt` é o artefato de comparação (máquina); este
módulo gera a visão legível — cada violação com regra, ADR, arquivo:linha
e o trecho de código. Gerado por `manage.py architecture_report`.
"""

import html
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

from .checks import RULES, load_baseline, scan_codebase


@dataclass(frozen=True)
class Row:
    """Linha do relatório; `status` é "nova" | "congelada" (vs. baseline)."""

    rule: str
    path: str
    qualname: str
    lineno: int
    status: str
    snippet: str
    rule_msg: str


def _snippet(path, lineno):
    p = Path(path)
    if not p.is_absolute():
        p = Path(settings.BASE_DIR) / p
    try:
        return p.read_text().splitlines()[lineno - 1].strip()
    except (OSError, IndexError):
        return ""


def collect_rows():
    """Cada violação encontrada + status (nova vs. congelada no baseline)."""
    remaining = Counter(load_baseline())
    rows = []
    for v in scan_codebase():
        if remaining.get(v.key, 0):
            remaining[v.key] -= 1
            status = "congelada"
        else:
            status = "nova"
        rows.append(
            Row(
                rule=v.rule,
                path=v.path,
                qualname=v.qualname,
                lineno=v.lineno,
                status=status,
                snippet=_snippet(v.path, v.lineno),
                rule_msg=RULES[v.rule][1],
            )
        )
    return rows


_CSS = """
body { font-family: -apple-system, "Segoe UI", Roboto, monospace; margin: 2rem;
       color: #1a1a1a; }
h1 { font-size: 1.3rem; } h2 { font-size: 1.05rem; margin-top: 2rem; }
.meta { color: #555; font-size: .85rem; }
table { border-collapse: collapse; width: 100%; font-size: .82rem; }
th, td { border: 1px solid #ddd; padding: .4rem .55rem; text-align: left;
         vertical-align: top; }
th { background: #f4f4f4; }
code { background: #f4f4f4; padding: .1rem .3rem; }
pre { margin: 0; white-space: pre-wrap; }
.nova { background: #fdecea; }
.congelada { color: #666; }
.badge { display: inline-block; padding: .05rem .45rem; border-radius: .6rem;
         font-size: .72rem; font-weight: 600; }
.badge.nova { background: #d32f2f; color: #fff; }
.badge.congelada { background: #e0e0e0; color: #555; }
.rules { font-size: .82rem; color: #444; }
.foot { margin-top: 2rem; font-size: .78rem; color: #777; }
"""


def _row_html(row):
    return (
        f'<tr class="{row.status}">'
        f'<td><span class="badge {row.status}">{row.status}</span></td>'
        f"<td><code>{html.escape(row.rule)}</code></td>"
        f"<td><code>{html.escape(row.path)}:{row.lineno}</code><br>"
        f"<code>{html.escape(row.qualname)}</code></td>"
        f"<td>{html.escape(row.rule_msg)}</td>"
        f"<td><pre>{html.escape(row.snippet)}</pre></td>"
        "</tr>"
    )


def render_html(rows):
    new = [r for r in rows if r.status == "nova"]
    frozen = [r for r in rows if r.status == "congelada"]
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    rules_legend = "".join(
        f"<li><code>{rid}</code> — {html.escape(msg)}</li>"
        for rid, (_, msg) in sorted(RULES.items())
    )
    table_head = (
        "<table><tr><th>status</th><th>regra</th><th>local</th>"
        "<th>violação</th><th>código</th></tr>"
    )
    new_table = table_head + "".join(_row_html(r) for r in new) + "</table>"
    frozen_table = table_head + "".join(_row_html(r) for r in frozen) + "</table>"

    return f"""<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8">
<title>Relatório — gates de arquitetura</title>
<style>{_CSS}</style></head>
<body>
<h1>Gates de arquitetura — relatório (ADR-0033)</h1>
<p class="meta">Gerado em {ts} UTC ·
<strong>{len(new)}</strong> violação(ões) nova(s) ·
<strong>{len(frozen)}</strong> congelada(s) no baseline</p>
<ul class="rules">{rules_legend}</ul>
<h2>Violações novas (falham o <code>manage.py check</code>)</h2>
{new_table if new else "<p>Nenhuma — a base está limpa além da dívida congelada.</p>"}
<h2>Dívida congelada (<code>core/architecture_baseline.txt</code>)</h2>
{frozen_table if frozen else "<p>Baseline vazio.</p>"}
<p class="foot">Regerar baseline: <code>python manage.py
generate_architecture_baseline</code> — nunca para esconder violação nova
(o diff do baseline é revisado em PR).</p>
</body></html>
"""


def build_report():
    return render_html(collect_rows())
