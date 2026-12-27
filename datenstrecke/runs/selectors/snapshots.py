from collections.abc import Iterator

from django.db.models import Q, QuerySet

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.store import store_open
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


def snapshot_export(*, project: Project, environment: str, node: str) -> Iterator[bytes]:
    """The Parquet file of the current snapshot, in pieces."""
    snapshot = snapshot_current(project=project, environment=environment, node=node)
    if snapshot is None or not snapshot.manifest.get("output"):
        raise ApplicationError(f"{node} has no rows in {environment}", code="no_snapshot")
    store = store_open(project.slug)
    path = f"{store.folder(node, snapshot.fingerprint)}/{snapshot.manifest['output']['file']}"

    # A generator of its own, so that the error above comes before the answer has started.
    def chunks() -> Iterator[bytes]:
        with store.files.open(path, "rb") as file:
            while chunk := file.read(1024 * 1024):
                yield chunk

    return chunks()
