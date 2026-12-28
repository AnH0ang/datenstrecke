from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.runs.services.pointers import PointerService
from datenstrecke.server.lib.exceptions import ApplicationError


async def version_promote(
    session: Session, project: m.Project, environment: str, snapshot: m.Snapshot, *, actor: m.User
) -> None:
    """Promote a version or roll back to one. Scoring uses it from its next build on."""
    latest = await session.scalars(
        select(m.CheckResult)
        .where(
            m.CheckResult.project_id == project.id,
            m.CheckResult.node == snapshot.node,
            m.CheckResult.fingerprint == snapshot.fingerprint,
            m.CheckResult.environment == environment,
        )
        .distinct(m.CheckResult.key)
        .order_by(m.CheckResult.key, m.CheckResult.created_at.desc())
    )
    blocking = next((check for check in latest if check.blocks), None)
    if blocking:
        raise ApplicationError(f"This version failed a check in {environment}: {blocking.label}", code="checks_failed")
    await PointerService(session).move(project, environment, snapshot, actor)
