"""Gera relatório HTML das violações de arquitetura (BE-51, ADR-0033).

`python manage.py architecture_report` → `architecture_report.html` na
raiz do repo (gitignored); `--open` abre no browser. Roda com
`requires_system_checks = []` mesmo havendo violações novas — é
justamente pra inspecioná-las.
"""

import webbrowser
from pathlib import Path

from django.core.management.base import BaseCommand

from core.report import build_report


class Command(BaseCommand):
    help = "Gera relatório HTML das violações dos gates de arquitetura."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default="architecture_report.html",
            help="destino do HTML (default: raiz do repo)",
        )
        parser.add_argument(
            "--open",
            action="store_true",
            help="abre o relatório no browser após gerar",
        )

    def handle(self, *args, **options):
        output = Path(options["output"]).resolve()
        output.write_text(build_report())
        self.stdout.write(f"Relatório gerado: {output}")
        if options["open"]:
            webbrowser.open(output.as_uri())
