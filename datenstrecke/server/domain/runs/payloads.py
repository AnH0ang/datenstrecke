from datetime import UTC, datetime
from typing import Any

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.connections.services.connections import ConnectionService
from datenstrecke.server.domain.runs.services.pointers import PointerService
from datenstrecke.server.settings import settings_get


async def payload_make(
    session: Session, project: m.Project, *, environment: str, commit: str, **values: Any
) -> tuple[dict[str, Any], dict[str, str]]:
    """The payload of a task of the engine, and the secrets that go beside it."""
    settings = settings_get()
    bindings, secrets = await ConnectionService(session).resolve(project, environment)
    payload = {
        "project": project.slug,
        "store": settings.server.store,
        "environment": environment,
        "connections": bindings,
        "current": await PointerService(session).fingerprints(project, environment),
        "tracking_uri": settings.mlflow.tracking_uri,
        "workspace": project.slug,
        "commit": commit,
        "run_date": datetime.now(UTC).date().isoformat(),
        **values,
    }
    return payload, secrets
