from sqlalchemy import select, true
from sqlalchemy.orm import contains_eager

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.runs.schemas import InboxItem


async def inbox_read(session: Session, principal: Principal) -> list[InboxItem]:
    """Approvals the user may give, and runs that failed in `prod` and have not succeeded since."""
    items = [*await approvals_waiting(session, principal), *await runs_broken(session, principal)]
    return sorted(items, key=lambda item: item.created_at, reverse=True)


async def approvals_waiting(session: Session, principal: Principal) -> list[InboxItem]:
    found = await session.scalars(
        select(m.Approval)
        .join(m.Approval.run)
        .join(m.Run.project)
        .where(m.Approval.status == "waiting", principal.projects(Scope.PROJECT_READ))
        .options(contains_eager(m.Approval.run).contains_eager(m.Run.project))
    )
    return [
        InboxItem(
            kind="approval",
            project=approval.run.project.slug,
            environment=approval.run.environment,
            run=approval.run_id,
            node=approval.node,
            text=f"{approval.node} waits for an approval",
            created_at=approval.created_at,
            can_decide=principal.holds(Scope.RUN_APPROVE, approval.run.project.slug, approval.run.environment),
        )
        for approval in found
    ]


async def runs_broken(session: Session, principal: Principal) -> list[InboxItem]:
    """The last run of each project, if it failed, with its first broken step."""
    last = (
        select(m.Run.id, m.Run.status, m.Run.error, m.Run.finished_at)
        .where(
            m.Run.project_id == m.Project.id,
            m.Run.environment == m.PROD,
            m.Run.finished_at.is_not(None),
            m.Run.status != "cancelled",
        )
        .order_by(m.Run.finished_at.desc())
        .limit(1)
        .lateral("last")
    )
    broken = (
        select(m.NodeExecution.node, m.NodeExecution.error.label("reason"))
        .where(m.NodeExecution.run_id == last.c.id, m.NodeExecution.status == "failed")
        .order_by(m.NodeExecution.position)
        .limit(1)
        .lateral("broken")
    )
    rows = await session.execute(
        select(m.Project.slug, last, broken)
        .select_from(m.Project)
        .join(last, true())
        .outerjoin(broken, true())
        .where(
            last.c.status == "failed",
            principal.projects(Scope.PROJECT_READ),
            principal.projects(Scope.RUN_READ, m.PROD),
        )
    )
    return [
        InboxItem(
            kind="check" if (row.reason or "").startswith("checks failed") else "run",
            project=row.slug,
            environment=m.PROD,
            run=row.id,
            node=row.node or "",
            text=(f"{row.node}: {row.reason}" if row.node else row.error) or "The run failed",
            created_at=row.finished_at,
            can_decide=False,
        )
        for row in rows
    ]
