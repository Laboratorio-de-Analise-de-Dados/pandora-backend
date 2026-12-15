"""Regera `core/architecture_baseline.txt` com as violações atuais.

Uso legítimo: congelar dívida já revisada. Regerar para esconder
violação nova é anti-padrão — o diff do baseline é revisado em PR
(ADR-0033). Roda com `requires_system_checks = []`: sem o baseline o
próprio check falha, então o comando precisa rodar antes dele.
"""

from django.core.management.base import BaseCommand

from core.checks import BASELINE_FILE, scan_codebase

HEADER = """\
# Baseline de violações de arquitetura (ADR-0033) — uma por linha:
#   relpath|qualname|RULE
# Regenerar: python manage.py generate_architecture_baseline
# Nunca regerar para esconder violação nova — o diff deste arquivo é
# revisado em PR; cada linha é uma dívida a pagar.
"""


class Command(BaseCommand):
    help = "Regera o baseline dos checks de arquitetura (tag `architecture`)."
    requires_system_checks = []

    def handle(self, *args, **options):
        violations = scan_codebase()
        keys = sorted(v.key for v in violations)
        BASELINE_FILE.write_text(HEADER + "\n".join(keys) + "\n")
        self.stdout.write(f"{len(keys)} violação(ões) congelada(s) em {BASELINE_FILE}")
