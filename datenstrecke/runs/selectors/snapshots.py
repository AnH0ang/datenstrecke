from django.db.models import Q, QuerySet

from datenstrecke.projects.models import Project
from datenstrecke.runs.models import NodeExecution, Pointer, Snapshot


def pointers_get(*, project: Project, environment: str) -> dict[str, str]:
    """Dataset to the fingerprint of its current snapshot."""
    return dict(Pointer.objects.filter(project=project, environment=environment).values_list("node", "fingerprint"))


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
        .select_related("run")
        .order_by("-built_at")
    )


def storage_used(*, project: Project, environment: str) -> int:
    """Bytes of the snapshots that were built first in an environment."""
    return sum(Snapshot.objects.filter(project=project, environment=environment).values_list("size", flat=True))
