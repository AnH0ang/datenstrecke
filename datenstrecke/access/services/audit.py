from typing import Any

from datenstrecke.access.models import AuditEntry
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def audit_record(
    *,
    actor: User,
    operation: str,
    outcome: str = AuditEntry.Outcome.ALLOWED,
    token: Any = None,
    scope: str = "",
    project: str = "",
    organization: str = "",
    environment: str = "",
    target: str = "",
    request_id: str = "",
) -> AuditEntry:
    """What a request names can be anything, so it is cut to what fits. A long name must not fail the request."""
    owner = Project.objects.filter(slug=project).values_list("id", "organization__slug").first() if project else None
    entry = AuditEntry(
        principal=actor.email or actor.username,
        token=token.name if token else "",
        operation=operation,
        scope=scope,
        project=project[:64],
        project_key=owner[0].hex if owner else "",
        organization=owner[1] if owner else organization[:48],
        environment=environment[:128],
        target=target[:300],
        outcome=outcome,
        request_id=request_id[:64],
    )
    entry.full_clean()
    entry.save()
    return entry
