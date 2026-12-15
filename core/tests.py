"""Testes dos quality gates de arquitetura (ADR-0033, BE-51).

Os checks são AST estático sobre views*/serializers dos apps do projeto;
estes testes exercitam `core.checks` com arquivos sintéticos em tmpdir —
sem dados de paciente, sem fixtures de banco.
"""

import subprocess
import sys
import textwrap
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase

from core import checks as arch
from core import report


class ScanFileTests(SimpleTestCase):
    def scan(self, source, filename="views.py"):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / filename
            path.write_text(textwrap.dedent(source))
            return arch.scan_file(path)

    def rules(self, violations):
        return sorted(v.rule for v in violations)

    def test_view_sem_permission_classes_falha(self):
        violations = self.scan("""
            from rest_framework.views import APIView

            class MyView(APIView):
                def get(self, request):
                    return Response({})
            """)
        self.assertEqual(self.rules(violations), ["ARCH001"])
        self.assertEqual(violations[0].qualname, "MyView")

    def test_view_com_permission_classes_vazia_passa(self):
        """`permission_classes = []` é declaração explícita (endpoint
        público deliberado) — o gate cobre omissão, não a escolha de abrir.
        """
        violations = self.scan("""
            class PublicView(APIView):
                permission_classes = []
            """)
        self.assertEqual(violations, [])

    def test_view_herda_permission_classes_de_base_no_mesmo_arquivo(self):
        violations = self.scan("""
            class Base(APIView):
                permission_classes = [IsAuthenticated]

            class ChildView(Base):
                pass
            """)
        self.assertEqual(violations, [])

    def test_view_herda_de_base_confiavel_passa(self):
        """InternalServiceView declara permission_classes=[] em utils/ —
        fora do escopo do AST; a base é confiável por definição.
        """
        violations = self.scan("""
            class InternalJobClaimView(InternalServiceView):
                def post(self, request):
                    pass
            """)
        self.assertEqual(violations, [])

    def test_viewset_sem_permission_classes_falha(self):
        violations = self.scan("""
            from rest_framework.viewsets import ModelViewSet

            class ItemViewSet(ModelViewSet):
                queryset = Item.objects.all()
            """)
        self.assertEqual(self.rules(violations), ["ARCH001"])
        self.assertEqual(violations[0].qualname, "ItemViewSet")

    def test_viewset_com_permission_classes_passa(self):
        violations = self.scan("""
            from rest_framework.viewsets import GenericViewSet

            class ItemViewSet(GenericViewSet):
                permission_classes = [IsAuthenticated]
            """)
        self.assertEqual(violations, [])

    def test_api_view_sem_permission_classes_falha(self):
        violations = self.scan("""
            from rest_framework.decorators import api_view

            @api_view(["GET"])
            def health_custom(request):
                return Response({})
            """)
        self.assertEqual(self.rules(violations), ["ARCH001"])
        self.assertEqual(violations[0].qualname, "health_custom")

    def test_api_view_com_permission_classes_passa(self):
        violations = self.scan("""
            from rest_framework.decorators import api_view, permission_classes

            @api_view(["GET"])
            @permission_classes([IsAuthenticated])
            def health_custom(request):
                return Response({})
            """)
        self.assertEqual(violations, [])

    def test_objects_get_cru_em_view_falha(self):
        violations = self.scan("""
            class DetailView(APIView):
                permission_classes = [IsAuthenticated]

                def get(self, request, pk):
                    obj = ExperimentModel.objects.get(pk=pk)
                    return Response({})
            """)
        self.assertEqual(self.rules(violations), ["ARCH002"])

    def test_objects_get_encadeado_em_view_falha(self):
        violations = self.scan("""
            def helper():
                return ExperimentModel.objects.filter(active=True).get(pk=1)
            """)
        self.assertEqual(self.rules(violations), ["ARCH002"])

    def test_get_object_or_404_escopado_passa(self):
        violations = self.scan("""
            def get(self, request, pk):
                obj = get_object_or_404(
                    experiments_visible_to(request.user), id=pk
                )
            """)
        self.assertEqual(violations, [])

    def test_objects_get_em_serializer_nao_e_escopo_da_regra(self):
        """A regra ARCH002 é "em view" (IDOR de lookup de URL); validators
        de serializer com try/except DoesNotExist são o padrão correto.
        """
        violations = self.scan(
            """
            def validate_token(self, value):
                try:
                    return Invite.objects.get(token=value)
                except Invite.DoesNotExist:
                    raise ValidationError("inválido")
            """,
            filename="serializers.py",
        )
        self.assertEqual(violations, [])

    def test_delete_em_view_falha(self):
        violations = self.scan("""
            class ThingView(APIView):
                permission_classes = [IsAuthenticated]

                def delete(self, request, pk):
                    instance.delete()
            """)
        self.assertEqual(self.rules(violations), ["ARCH003"])

    def test_delete_em_serializer_falha(self):
        violations = self.scan(
            """
            def update(self, instance, data):
                instance.children.all().delete()
            """,
            filename="serializers.py",
        )
        self.assertEqual(self.rules(violations), ["ARCH003"])

    def test_arquivo_fora_do_escopo_e_ignorado(self):
        for filename in ("models.py", "services.py", "tasks.py", "admin.py"):
            violations = self.scan(
                """
                def wipe():
                    Thing.objects.get(pk=1)
                    thing.delete()
                """,
                filename=filename,
            )
            self.assertEqual(violations, [], filename)


class BaselineTests(SimpleTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "views.py"

    def scan(self, source):
        self.path.write_text(textwrap.dedent(source))
        return arch.scan_file(self.path)

    def test_violacao_no_baseline_nao_falha(self):
        source = """
        class OldView(APIView):
            def get(self, request):
                instance.delete()
        """
        violations = self.scan(source)
        baseline = Counter(v.key for v in violations)
        self.assertEqual(arch.filter_baseline(violations, baseline), [])

    def test_violacao_nova_mesmo_arquivo_falha(self):
        violations = self.scan("""
            class OldView(APIView):
                def delete(self, request):
                    instance.delete()

            class NewView(APIView):
                permission_classes = [IsAuthenticated]

                def delete(self, request):
                    other.delete()
            """)
        baseline = Counter(v.key for v in violations if v.qualname == "OldView.delete")
        remaining = arch.filter_baseline(violations, baseline)
        self.assertEqual(self._rules(remaining), ["ARCH001", "ARCH003"])

    def test_baseline_obsoleta_reportada(self):
        violations = self.scan("""
            class CleanView(APIView):
                permission_classes = [IsAuthenticated]
            """)
        baseline = Counter(
            {
                "analytics/views.py|OldView.delete|ARCH003": 1,
                "accounts/views.py|LegacyView|ARCH001": 2,
            }
        )
        stale = arch.find_stale_baseline(violations, baseline)
        self.assertEqual(
            stale,
            [
                ("accounts/views.py|LegacyView|ARCH001", 2),
                ("analytics/views.py|OldView.delete|ARCH003", 1),
            ],
        )

    def test_baseline_obsoleta_gera_warning_no_check(self):
        warnings = arch.stale_baseline_warnings(
            [("analytics/views.py|OldView.delete|ARCH003", 1)]
        )
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].id, "core.W001")
        self.assertIn("analytics/views.py|OldView.delete|ARCH003", warnings[0].msg)

    def _rules(self, violations):
        return sorted(v.rule for v in violations)


class ReportTests(SimpleTestCase):
    def test_render_html_marca_status_regra_e_snippet(self):
        row = report.Row(
            rule="ARCH003",
            path="analytics/views.py",
            qualname="Foo.post",
            lineno=10,
            status="nova",
            snippet="x.delete()",
            rule_msg="não deleta",
        )
        doc = report.render_html([row])
        self.assertIn("ARCH003", doc)
        self.assertIn("nova", doc)
        self.assertIn("Foo.post", doc)
        self.assertIn("x.delete()", doc)

    def test_command_gera_html_com_divida_congelada(self):
        """Base real: 3 violações congeladas e nenhuma nova — a seção de
        novas sai vazia ("Nenhuma").
        """
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.html"
            call_command("architecture_report", output=str(out))
            content = out.read_text()
        self.assertIn("congelada", content)
        self.assertIn("ARCH001", content)
        self.assertIn("ARCH003", content)
        self.assertIn("Nenhuma", content)


class DiffGateCheckTests(SimpleTestCase):
    """Check `architecture` que embrulha scripts/diff_checks.py (ADR-0036)."""

    VIOLATING_DIFF = textwrap.dedent("""\
        diff --git a/accounts/new_module.py b/accounts/new_module.py
        new file mode 100644
        index 0000000..2222222
        --- /dev/null
        +++ b/accounts/new_module.py
        @@ -0,0 +1,4 @@
        +# comentario solto explicando nada
        +x = 1
        +y = 2
        +z = 3
        diff --git a/accounts/tests.py b/accounts/tests.py
        index 1111111..2222222 100644
        --- a/accounts/tests.py
        +++ b/accounts/tests.py
        @@ -1,1 +1,2 @@
        +    def test_x(self):
        """)

    RENAME_DIFF = textwrap.dedent("""\
        diff --git a/accounts/old_name.py b/accounts/new_name.py
        similarity index 90%
        rename from accounts/old_name.py
        rename to accounts/new_name.py
        index 1111111..2222222 100644
        --- a/accounts/old_name.py
        +++ b/accounts/new_name.py
        @@ -1,3 +1,3 @@
        -x = 1
        -y = 2
        +x = 1
        +y = 2
         unchanged_tail = True
        """)

    def run_script(self, diff_text):
        """Roda o script vendored real sobre um diff fabricado (--diff-file)."""
        with TemporaryDirectory() as tmp:
            patch_file = Path(tmp) / "diff.patch"
            patch_file.write_text(diff_text)
            return subprocess.run(
                [
                    sys.executable,
                    "scripts/diff_checks.py",
                    "--mode",
                    "hard",
                    "--diff-file",
                    str(patch_file),
                ],
                cwd=settings.BASE_DIR,
                capture_output=True,
                text=True,
                check=False,
            )

    def test_violacao_no_diff_vira_error_com_arquivo_linha_e_regra(self):
        completed = self.run_script(self.VIOLATING_DIFF)
        self.assertEqual(completed.returncode, 1)
        errors = arch.parse_diff_failures(completed.stdout)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].id, "core.E004")
        self.assertIn("accounts/new_module.py:1", errors[0].msg)
        self.assertEqual(errors[0].obj, "loose-comment")

    def test_rename_puro_e_isento(self):
        """Linhas `+` idênticas a `-` no mesmo arquivo nunca são cobradas."""
        completed = self.run_script(self.RENAME_DIFF)
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(arch.parse_diff_failures(completed.stdout), [])

    def test_base_ref_ordem_env_depois_origin_main(self):
        exists = lambda ref: ref == "origin/main"
        self.assertEqual(arch.diff_base_ref(env={}, ref_exists=exists), "origin/main")
        explicit = lambda ref: ref == "upstream/dev"
        self.assertEqual(
            arch.diff_base_ref(
                env={"GATES_BASE_REF": "upstream/dev"}, ref_exists=explicit
            ),
            "upstream/dev",
        )

    def test_sem_base_ref_noop_silencioso(self):
        """Repo sem .git/remoto (imagem Docker, produção): sai cedo, sem
        subprocess e sem findings — manage.py check nunca quebra por isso.
        """
        self.assertIsNone(arch.diff_base_ref(env={}, ref_exists=lambda ref: False))
        with mock.patch.object(
            arch, "diff_base_ref", return_value=None
        ), mock.patch.object(arch.subprocess, "run") as run:
            self.assertEqual(arch.diff_gate_checks(None), [])
        run.assert_not_called()

    def test_check_converte_stdout_em_errors(self):
        fake = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="[FAIL] (test-first) accounts/views.py:1: code_dirs "
            "touched without any test file in diff\n",
            stderr="",
        )
        with mock.patch.object(
            arch, "diff_base_ref", return_value="origin/main"
        ), mock.patch.object(arch.subprocess, "run", return_value=fake):
            errors = arch.diff_gate_checks(None)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].id, "core.E004")
        self.assertIn("accounts/views.py:1", errors[0].msg)

    def test_script_quebrado_vira_warning_nao_crash(self):
        """Exit != 0 sem linha FAIL = script falhou — vira Warning, nunca
        derruba o check.
        """
        fake = subprocess.CompletedProcess(
            args=[], returncode=2, stdout="", stderr="boom"
        )
        with mock.patch.object(
            arch, "diff_base_ref", return_value="origin/main"
        ), mock.patch.object(arch.subprocess, "run", return_value=fake):
            findings = arch.diff_gate_checks(None)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].id, "core.W002")


class CodebaseScanTests(SimpleTestCase):
    """A base real só pode ter violações já congeladas no baseline."""

    def test_codebase_sem_violacoes_novas(self):
        violations = arch.scan_codebase()
        baseline = arch.load_baseline()
        novas = arch.filter_baseline(violations, baseline)
        self.assertEqual(novas, [])

    def test_check_command_passa_na_base(self):
        """Não levanta SystemCheckError — a dívida está baselined."""
        call_command("check", tags=["architecture"])
