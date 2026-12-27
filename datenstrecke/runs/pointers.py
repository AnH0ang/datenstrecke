"""Which snapshot of each dataset is the current one of an environment."""

from django.db import transaction

from datenstrecke.access.services import audit_record
from datenstrecke.integrations.mlflow import model_alias_set
from datenstrecke.projects.models import Project, environment_of
from datenstrecke.runs.models import Pointer, Snapshot
from datenstrecke.users.models import User


def pointers_get(*, project: Project, environment: str) -> dict[str, str]:
    return dict(Pointer.objects.filter(project=project, environment=environment).values_list("node", "fingerprint"))


@transaction.atomic
def pointer_move(*, project: Project, environment: str, snapshot: Snapshot, actor: User) -> Pointer:
    """Make a snapshot the current one of its dataset."""
    before = Pointer.objects.filter(project=project, environment=environment, node=snapshot.node).first()
    if before and before.snapshot_id == snapshot.id:
        return before
    pointer, _ = Pointer.objects.update_or_create(
        project=project,
        environment=environment,
        node=snapshot.node,
        defaults={"fingerprint": snapshot.fingerprint, "snapshot": snapshot, "moved_by": actor},
    )
    audit_record(
        actor=actor,
        operation="pointer_move",
        project=project.slug,
        environment=environment,
        target=f"{snapshot.node}@{snapshot.fingerprint}",
    )
    if snapshot.kind == "model":
        version = snapshot.manifest["model"]["version"]
        transaction.on_commit(
            lambda: model_alias_set(project=project.slug, node=snapshot.node, environment=environment, version=version)
        )
    return pointer


def pointers_copy(*, project: Project, source: str, target: str) -> None:
    """A new environment starts with what its origin points at. No data is copied."""
    for pointer in Pointer.objects.filter(project=project, environment=environment_of(source)):
        Pointer.objects.update_or_create(
            project=project,
            environment=target,
            node=pointer.node,
            defaults={"fingerprint": pointer.fingerprint, "snapshot": pointer.snapshot},
        )
