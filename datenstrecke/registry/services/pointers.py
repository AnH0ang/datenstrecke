from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import CheckResult, Pointer, Snapshot
from datenstrecke.runs.services.pointers import pointer_move
from datenstrecke.users.models import User


def model_pointer_move(*, project: Project, environment: str, snapshot: Snapshot, actor: User) -> Pointer:
    """Promote a version or roll back to one. Scoring uses it from its next build on."""
    failed = CheckResult.objects.filter(
        project=project, node=snapshot.node, fingerprint=snapshot.fingerprint, environment=environment
    ).order_by("key", "-created_at")
    blocking = [check for check in failed.distinct("key") if check.blocks]
    if blocking:
        raise ApplicationError(
            _("This version failed a check in {environment}: {label}"),
            code="checks_failed",
            values={"environment": environment, "label": blocking[0].label},
        )
    return pointer_move(project=project, environment=environment, snapshot=snapshot, actor=actor)
