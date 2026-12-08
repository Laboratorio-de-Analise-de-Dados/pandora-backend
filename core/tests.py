"""Testes dos quality gates de arquitetura (ADR-0033, BE-51).

Os checks são AST estático sobre views*/serializers dos apps do projeto;
estes testes exercitam `core.checks` com arquivos sintéticos em tmpdir —
sem dados de paciente, sem fixtures de banco.
"""

import textwrap
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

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
        violations = self.scan(
            """
            from rest_framework.views import APIView

            class MyView(APIView):
                def get(self, request):
                    return Response({})
            """
        )
        self.assertEqual(self.rules(violations), ["ARCH001"])
        self.assertEqual(violations[0].qualname, "MyView")

    def test_view_com_permission_classes_vazia_passa(self):
        # `permission_classes = []` é declaração explícita (endpoint público
        # deliberado) — o gate cobre omissão, não a escolha de abrir.
        violations = self.scan(
            """
            class PublicView(APIView):
                permission_classes = []
            """
        )
        self.assertEqual(violations, [])

    def test_view_herda_permission_classes_de_base_no_mesmo_arquivo(self):
        violations = self.scan(
            """
            class Base(APIView):
                permission_classes = [IsAuthenticated]

            class ChildView(Base):
                pass
            """
        )
        self.assertEqual(violations, [])

    def test_view_herda_de_base_confiavel_passa(self):
        # InternalServiceView declara permission_classes=[] em utils/ —
        # fora do escopo do AST; a base é confiável por definição.
        violations = self.scan(
            """
            class InternalJobClaimView(InternalServiceView):
                def post(self, request):
                    pass
            """
        )
        self.assertEqual(violations, [])

    def test_viewset_sem_permission_classes_falha(self):
        violations = self.scan(
            """
            from rest_framework.viewsets import ModelViewSet

            class ItemViewSet(ModelViewSet):
                queryset = Item.objects.all()
            """
        )
        self.assertEqual(self.rules(violations), ["ARCH001"])
        self.assertEqual(violations[0].qualname, "ItemViewSet")

    def test_viewset_com_permission_classes_passa(self):
        violations = self.scan(
            """
            from rest_framework.viewsets import GenericViewSet

            class ItemViewSet(GenericViewSet):
                permission_classes = [IsAuthenticated]
            """
        )
        self.assertEqual(violations, [])

    def test_api_view_sem_permission_classes_falha(self):
        violations = self.scan(
            """
            from rest_framework.decorators import api_view

            @api_view(["GET"])
            def health_custom(request):
                return Response({})
            """
        )
        self.assertEqual(self.rules(violations), ["ARCH001"])
        self.assertEqual(violations[0].qualname, "health_custom")

    def test_api_view_com_permission_classes_passa(self):
        violations = self.scan(
            """
            from rest_framework.decorators import api_view, permission_classes

            @api_view(["GET"])
            @permission_classes([IsAuthenticated])
            def health_custom(request):
                return Response({})
            """
        )
        self.assertEqual(violations, [])

    def test_objects_get_cru_em_view_falha(self):
        violations = self.scan(
            """
            class DetailView(APIView):
                permission_classes = [IsAuthenticated]

                def get(self, request, pk):
                    obj = ExperimentModel.objects.get(pk=pk)
                    return Response({})
            """
        )
        self.assertEqual(self.rules(violations), ["ARCH002"])

    def test_objects_get_encadeado_em_view_falha(self):
        violations = self.scan(
            """
            def helper():
                return ExperimentModel.objects.filter(active=True).get(pk=1)
            """
        )
        self.assertEqual(self.rules(violations), ["ARCH002"])

    def test_get_object_or_404_escopado_passa(self):
        violations = self.scan(
            """
            def get(self, request, pk):
                obj = get_object_or_404(
                    experiments_visible_to(request.user), id=pk
                )
            """
        )
        self.assertEqual(violations, [])

    def test_objects_get_em_serializer_nao_e_escopo_da_regra(self):
        # A regra ARCH002 é "em view" (IDOR de lookup de URL). Validators de
        # serializer com try/except DoesNotExist são o padrão correto.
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
        violations = self.scan(
            """
            class ThingView(APIView):
                permission_classes = [IsAuthenticated]

                def delete(self, request, pk):
                    instance.delete()
            """
        )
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
        violations = self.scan(
            """
            class OldView(APIView):
                def delete(self, request):
                    instance.delete()

            class NewView(APIView):
                permission_classes = [IsAuthenticated]

                def delete(self, request):
                    other.delete()
            """
        )
        baseline = Counter(v.key for v in violations if v.qualname == "OldView.delete")
        remaining = arch.filter_baseline(violations, baseline)
        self.assertEqual(self._rules(remaining), ["ARCH001", "ARCH003"])

    def test_baseline_obsoleta_reportada(self):
        violations = self.scan(
            """
            class CleanView(APIView):
                permission_classes = [IsAuthenticated]
            """
        )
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
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.html"
            call_command("architecture_report", output=str(out))
            content = out.read_text()
        # base real: 3 violações congeladas, nenhuma nova
        self.assertIn("congelada", content)
        self.assertIn("ARCH001", content)
        self.assertIn("ARCH003", content)
        self.assertIn("Nenhuma", content)  # seção de novas vazia


class CodebaseScanTests(SimpleTestCase):
    """A base real só pode ter violações já congeladas no baseline."""

    def test_codebase_sem_violacoes_novas(self):
        violations = arch.scan_codebase()
        baseline = arch.load_baseline()
        novas = arch.filter_baseline(violations, baseline)
        self.assertEqual(novas, [])

    def test_check_command_passa_na_base(self):
        # Não deve levantar SystemCheckError — a dívida está baselined.
        call_command("check", tags=["architecture"])
