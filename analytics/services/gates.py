"""Exclusão de gates — único ponto de delete via API (ADR-0034).

`GateModel` faz hard delete por decisão: a rastreabilidade e a reversão
vivem em `AnalysisRevision` append-only com snapshot completo de
subárvore, gravado na mesma transação do delete (ADR-0008). A
invalidação dos caches derivados (`invalidate_density`) roda depois da
exclusão — `signals.py` só cobre `post_save`.
"""

from django.db import transaction

from analytics.gate_scope import (
    PROPAGATING_SCOPES,
    effective_scope,
    gates_in_experiment_scope,
)
from analytics.history import gate_subtree_snapshots, record_revision
from analytics.models import AnalysisRevision, GateModel
from utils.internal_auth import Conflict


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


def _batch_targets(source_gates, *, scope, target_file_data_ids, include_source):
    """Resolve os gates atingidos a partir das fontes e do escopo pedido."""
    targets = {}
    for gate in source_gates:
        resolved_scope = effective_scope(scope, gate.file_data)
        if resolved_scope in PROPAGATING_SCOPES:
            scoped = gates_in_experiment_scope(
                gate,
                target_file_data_ids=target_file_data_ids,
                include_source=include_source,
                scope=resolved_scope,
            )
            for copy in scoped:
                targets[copy.id] = copy
            if include_source:
                targets[gate.id] = gate
        else:
            targets[gate.id] = gate
    return targets


def _assert_recursive_delete(targets, recursive):
    # A FK `parent` é CASCADE: apagar um gate leva os sub-gates junto. Sem
    # `recursive` a operação é recusada para o usuário não perder a árvore
    # abaixo sem ter escolhido isso.
    if recursive:
        return
    with_children = (
        GateModel.objects.filter(parent_id__in=list(targets.keys()))
        .exclude(id__in=list(targets.keys()))
        .exists()
    )
    if with_children:
        raise Conflict(
            "Os gates selecionados possuem sub-gates. Reenvie com "
            '"recursive": true para excluir a árvore inteira.'
        )


def _delete_targets(user, source_gate, targets, scope):
    """Delete atômico + revisão com snapshot; devolve (deleted, per_file)."""
    per_file = {}
    for gate in targets.values():
        per_file[gate.file_data_id] = per_file.get(gate.file_data_id, 0) + 1

    # BE-08: snapshot de cada alvo + subárvore antes do delete — a CASCADE
    # de `parent` leva os filhos junto e é o que viabiliza o revert.
    snapshots = {}
    for gate in targets.values():
        for gid, snap in gate_subtree_snapshots(gate).items():
            snapshots.setdefault(gid, snap)

    with transaction.atomic():
        deleted, _ = GateModel.objects.filter(id__in=list(targets.keys())).delete()
        record_revision(
            experiment=source_gate.file_data.experiment,
            action=AnalysisRevision.ACTION_DELETE,
            target_type=AnalysisRevision.TARGET_GATE,
            target_id=source_gate.id,
            user=user,
            scope=scope,
            payload_before={"gates": snapshots},
            affected_ids=[int(gid) for gid in snapshots],
            branch=source_gate.branch_id,
            summary=(
                f"excluiu {deleted} gate(s)"
                + (f" (escopo {scope})" if scope != "file" else "")
            ),
        )
    return deleted, per_file


def delete_gates_batch(
    user, source_gates, *, scope, target_file_data_ids, include_source, recursive
):
    """Exclusão em lote: resolve os alvos pelo escopo de cada gate fonte,
    grava uma única revisão com o snapshot de todas as subárvores e
    invalida a densidade por amostra. `source_gates` já vem da queryset
    escopada e autorizada na view.
    """
    targets = _batch_targets(
        source_gates,
        scope=scope,
        target_file_data_ids=target_file_data_ids,
        include_source=include_source,
    )
    if not targets:
        return {"deleted": 0, "details": []}

    _assert_recursive_delete(targets, recursive)
    deleted, per_file = _delete_targets(user, source_gates[0], targets, scope)

    from utils.density import invalidate_density

    for file_data_id in per_file:
        invalidate_density(file_data_id)

    return {
        "deleted": deleted,
        "details": [
            {"file_data_id": fd_id, "gates_deleted": count}
            for fd_id, count in per_file.items()
        ],
    }
