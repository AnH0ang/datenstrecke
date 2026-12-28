from typing import Any
from uuid import UUID

from litestar.concurrency import sync_to_thread
from sqlalchemy import Select, func, or_, select, true
from sqlalchemy.orm import joinedload, selectinload

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.runs.queries.durations import durations_usual
from datenstrecke.server.domain.runs.schemas import Log, RunDetail
from datenstrecke.server.integrations.store import log_read, store_open
from datenstrecke.server.lib.exceptions import NotFoundError

COLUMNS = [column for column in m.Run.__table__.columns if column.name != "plan"]


def runs_find(
    project: m.Project, environment: str, *, status: str = "", starter: str = "", node: str = "", trigger: str = ""
) -> Select[*tuple[Any, ...]]:
    """Runs with the number of their steps, which is counted only for the runs of the page that is asked for."""
    of_run = m.NodeExecution.run_id == m.Run.id
    counts = (
        select(
            func.count().filter(m.NodeExecution.status.not_in(["inlined", "kept"])).label("node_count"),
            func.count().filter(m.NodeExecution.status.in_(["built", "reused"])).label("node_done"),
        )
        .where(of_run)
        .lateral()
    )
    statement = (
        select(*COLUMNS, m.Run.duration.label("duration"), m.User.label.label("starter"), counts)
        .join(m.User, m.User.id == m.Run.created_by_id)
        .join(counts, true())
        .where(m.Run.project_id == project.id, m.Run.environment == environment)
    )
    if status:
        statement = statement.where(m.Run.status.in_(status.split(",")))
    if starter:
        statement = statement.where(m.Run.trigger != "" if starter == "trigger" else m.Run.trigger == "")
    if trigger:
        statement = statement.where(m.Run.trigger == trigger)
    if node:
        # A transform by its name, a dataset by the step that writes it.
        steps = select(m.NodeExecution.id).where(
            of_run, or_(m.NodeExecution.node == node, m.NodeExecution.outputs.contains([node]))
        )
        statement = statement.where(steps.exists())
    return statement


async def run_find(session: Session, project: m.Project, environment: str, run: UUID, *options: Any) -> m.Run:
    """A run of the environment that the caller was authorized for."""
    found = await session.scalar(
        select(m.Run)
        .where(m.Run.id == run, m.Run.project_id == project.id, m.Run.environment == environment)
        .options(joinedload(m.Run.created_by), *options)
    )
    if found is None:
        raise NotFoundError
    return found


async def run_read(session: Session, project: m.Project, environment: str, run: UUID) -> RunDetail:
    """A run with its steps, and how long each of them usually takes, to compare with."""
    found = await run_find(
        session,
        project,
        environment,
        run,
        selectinload(m.Run.nodes),
        selectinload(m.Run.checks),
        selectinload(m.Run.approvals).joinedload(m.Approval.decided_by),
    )
    usual = await durations_usual(session, project, [step.node for step in found.nodes])
    return RunDetail.of(found, usual_durations=usual)


async def log_find(session: Session, project: m.Project, environment: str, run: UUID, node: str, after: int) -> Log:
    """The text that a step wrote after a cursor."""
    known = await session.scalar(
        select(m.NodeExecution.id)
        .join(m.Run, m.Run.id == m.NodeExecution.run_id)
        .where(
            m.Run.id == run,
            m.Run.project_id == project.id,
            m.Run.environment == environment,
            m.NodeExecution.node == node,
        )
    )
    if known is None:
        raise NotFoundError
    return Log(*await sync_to_thread(log_read, store_open(project.slug), str(run), node, after))
