from uuid import UUID

from sqlalchemy import func, select, true

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.schemas import Health, LastRun
from datenstrecke.server.domain.runs.queries.checks import checks_newest, checks_of


async def health_read(session: Session, projects: list[UUID], environment: str) -> dict[UUID, Health]:
    """What needs attention in an environment, for any number of projects at once."""
    last = (
        select(m.Run.id, m.Run.status, m.Run.created_at, m.Run.finished_at, m.Run.trigger)
        .where(m.Run.project_id == m.Project.id, m.Run.environment == environment)
        .order_by(m.Run.created_at.desc())
        .limit(1)
        .lateral()
    )
    newest = checks_newest(projects, environment)
    broken = checks_of(newest, func.count().label("number"))
    broken = broken.where(m.CheckResult.status == "failed", m.CheckResult.severity == "error").lateral()
    failing = (
        select(newest.c.project_id, func.sum(broken.c.number).label("number"))
        .join(broken, true())
        .group_by(newest.c.project_id)
        .subquery()
    )
    waiting = (
        select(func.count())
        .select_from(m.Approval)
        .join(m.Run, m.Run.id == m.Approval.run_id)
        .where(m.Run.project_id == m.Project.id, m.Run.environment == environment, m.Approval.status == "waiting")
        .correlate(m.Project)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(
            m.Project.id.label("project"),
            func.coalesce(failing.c.number, 0).label("failing"),
            waiting.label("waiting"),
            last,
        )
        .select_from(m.Project)
        .outerjoin(last, true())
        .outerjoin(failing, failing.c.project_id == m.Project.id)
        .where(m.Project.id.in_(projects))
    )
    return {row.project: Health(LastRun.of(row) if row.status else None, int(row.failing), row.waiting) for row in rows}
