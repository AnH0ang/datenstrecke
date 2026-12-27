from typing import Any

from django.conf import settings
from django.utils import timezone

from datenstrecke.connections.selectors import connection_resolve
from datenstrecke.projects.models import Project
from datenstrecke.runs.selectors.snapshots import pointers_get


def payload_get(
    *, project: Project, environment: str, commit: str, **values: Any
) -> tuple[dict[str, Any], dict[str, str]]:
    """The payload of a runtime task and the secrets that go beside it."""
    bindings, secrets = connection_resolve(project=project, environment=environment)
    payload = {
        "project": project.slug,
        "store": settings.DATENSTRECKE_STORE,
        "environment": environment,
        "connections": bindings,
        "current": pointers_get(project=project, environment=environment),
        "tracking_uri": settings.MLFLOW_TRACKING_URI,
        "workspace": project.slug,
        "commit": commit,
        "run_date": timezone.localdate().isoformat(),
        **values,
    }
    return payload, secrets
