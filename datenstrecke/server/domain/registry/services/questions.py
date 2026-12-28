"""Questions about a version that need the model itself. The interactive pool answers them."""

from typing import Any

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.flows.tasks import task_run


async def snapshot_ask(
    session: Session, project: m.Project, environment: str, snapshot: m.Snapshot, type: str, **values: Any
) -> dict[str, Any]:
    """`type` names a class in `engine/questions`, and `values` are its fields."""
    question = {"type": type, "node": snapshot.node, "fingerprint": snapshot.fingerprint, **values}
    return await task_run(session, project, environment, "ask", question=question)
