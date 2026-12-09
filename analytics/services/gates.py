"""Exclusão de gates — único ponto de delete via API (ADR-0034).

`GateModel` faz hard delete por decisão: a rastreabilidade e a reversão
vivem em `AnalysisRevision` append-only com snapshot completo de
subárvore, gravado na mesma transação do delete (ADR-0008). A
invalidação dos caches derivados (`invalidate_density`) roda depois da
exclusão — `signals.py` só cobre `post_save`.
"""

from django.db import transaction

from analytics.history import gate_subtree_snapshots, record_revision
from analytics.models import AnalysisRevision


def delete_gate(user, gate):
    snapshots = gate_subtree_snapshots(gate)
    with transaction.atomic():
        record_revision(
            experiment=gate.file_data.experiment,
            action=AnalysisRevision.ACTION_DELETE,
            target_type=AnalysisRevision.TARGET_GATE,
            target_id=gate.id,
            user=user,
            payload_before={"gates": snapshots},
            affected_ids=[int(gid) for gid in snapshots],
            branch=gate.branch_id,
            summary=(
                f'excluiu o gate "{gate.name}" em {gate.file_data.file_name}'
                + (
                    f" ({len(snapshots) - 1} sub-gate(s) junto)"
                    if len(snapshots) > 1
                    else ""
                )
            ),
        )
        gate.delete()

    from utils.density import invalidate_density

    invalidate_density(gate.file_data_id)
