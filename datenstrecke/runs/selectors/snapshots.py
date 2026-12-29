from django.db.models import Q, QuerySet

from datenstrecke.common.utils import get_object
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import NodeExecution, Pointer, Run, Snapshot


def pointers_get(*, project: Project, environment: str) -> dict[str, str]:
    """Dataset to the fingerprint of its current snapshot."""
    return dict(Pointer.objects.filter(project=project, environment=environment).values_list("node", "fingerprint"))


def snapshots_find(*, project: Project, environment: str, fingerprints: dict[str, str]) -> dict[str, str]:
    """Dataset to the environment that has its snapshot: the given one if it built or used it, or the first that did."""
    snapshots = Snapshot.objects.filter(project=project, fingerprint__in=fingerprints.values())
    first = {
        node: built_in
        for node, fingerprint, built_in in snapshots.values_list("node", "fingerprint", "environment")
        if fingerprints.get(node) == fingerprint
    }
    status = NodeExecution.Status
    used = NodeExecution.objects.filter(run__project=project, run__environment=environment).exclude(
        status__in=[status.QUEUED, status.SKIPPED]
    )
    own = {*used.filter(fingerprint__in=fingerprints.values()).values_list("fingerprint", flat=True)}
    current = pointers_get(project=project, environment=environment)
    return {
        node: environment if fingerprints[node] in {*own, current.get(node)} else built_in
        for node, built_in in first.items()
    }


def datasets_renewed(*, run: Run) -> set[str]:
    """The datasets that got a new snapshot in the environment of a run: one that the run built, or one from a branch.

    Two runs can need the same dataset at once. Only the one that built it has renewed it.
    """
    outputs = {name for execution in run.nodes.filter(attempts__gt=0) for name in execution.outputs}
    moved = Pointer.objects.filter(
        project=run.project,
        environment=run.environment,
        node__in=outputs,
        updated_at__gte=run.started_at or run.created_at,
    )
    own = Q(snapshot__run=run) | ~Q(snapshot__environment=run.environment)
    return set(moved.filter(own).values_list("node", flat=True))


def snapshot_current(*, project: Project, environment: str, node: str) -> Snapshot | None:
    pointer = Pointer.objects.select_related("snapshot").filter(project=project, environment=environment, node=node)
    found = pointer.first()
    return found.snapshot if found else None


def snapshot_history(*, project: Project, environment: str, node: str) -> QuerySet[Snapshot]:
    """Snapshots that an environment built or pointed at, newest first."""
    used = NodeExecution.objects.filter(run__project=project, run__environment=environment, outputs__contains=[node])
    current = Pointer.objects.filter(project=project, environment=environment, node=node)
    return (
        Snapshot.objects.filter(project=project, node=node)
        .filter(Q(fingerprint__in=used.values("fingerprint")) | Q(fingerprint__in=current.values("fingerprint")))
        .order_by("-built_at")
    )


def snapshot_get(*, project: Project, environment: str, node: str, fingerprint: str) -> Snapshot:
    """One snapshot that an environment built or pointed at. Any other one belongs to somebody else's environment."""
    history = snapshot_history(project=project, environment=environment, node=node)
    return get_object(history, fingerprint=fingerprint)
