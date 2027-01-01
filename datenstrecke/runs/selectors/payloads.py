from typing import Any

from django.conf import settings
from django.utils import timezone

from datenstrecke.catalog.selectors.offers import shared_paths
from datenstrecke.catalog.selectors.sharing import shared_resolve
from datenstrecke.connections.selectors import connection_resolve, shared_binding_resolve
from datenstrecke.integrations.runtime import Tenancy
from datenstrecke.integrations.sandbox import Limits
from datenstrecke.organizations.limits import limits_get
from datenstrecke.projects.models import Project
from datenstrecke.runs.selectors.snapshots import pointers_get


def payload_get(
    *,
    project: Project,
    environment: str,
    commit: str,
    tested: dict[str, str] | None = None,
    plan: dict[str, Any] | None = None,
    overrides: dict[str, str] | None = None,
    **values: Any,
) -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
    """The payload of a runtime task, and beside it the secrets of each connection.

    `tested` names a shared connection that is tried out, and then the payload holds no other one. `values` are any
    other fields of `Payload`.
    """
    if tested:
        bindings, secrets = shared_binding_resolve(**tested)
    else:
        bindings, secrets = connection_resolve(project=project, environment=environment)
    # A step reads the snapshots that its plan has found. Any other task looks for the current ones.
    pinned = plan["shared"] if plan else None
    named = pinned or shared_paths(project=project, commit=commit, overrides=overrides or {})
    payload = {
        "project": project.slug,
        "folder": project.folder,
        "store": settings.DATENSTRECKE_STORE,
        "environment": environment,
        "connections": bindings,
        "shared": shared_resolve(project=project, paths=named, pinned=pinned),
        "current": pointers_get(project=project, environment=environment),
        "tracking_uri": settings.MLFLOW_TRACKING_URI,
        "workspace": project.folder,
        "commit": commit,
        "plan": plan,
        "overrides": overrides or {},
        "run_date": timezone.localdate().isoformat(),
        **values,
    }
    return payload, secrets


def tenancy_get(*, project: Project) -> Tenancy:
    """Whose packages the code of a project may share, and how much it may take."""
    limits = limits_get(organization=project.organization)
    return Tenancy(
        space=project.space,
        limits=Limits(
            memory=int((limits.memory_gb or 0) * 1024**3),
            cpus=limits.cpus or 0,
            seconds=(limits.step_minutes or 0) * 60,
        ),
    )
