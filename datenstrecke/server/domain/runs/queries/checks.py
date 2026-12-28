from collections import defaultdict
from datetime import timedelta
from typing import Any
from uuid import UUID

import msgspec
from sqlalchemy import CTE, FromClause, Select, select, true

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.runs.schemas import CheckResult

TABLE = m.CheckResult.__table__
SHOWN = [TABLE.c[name] for name in CheckResult.__struct_fields__]
"""Only what an answer has, because a month can have thousands of results."""


def checks_newest(projects: list[UUID], environment: str) -> CTE:
    """For every dataset of some projects, the run that checked it last.

    It jumps from one dataset to the next in the index, so its time grows with the datasets and not with their history.
    """

    def following(project: Any, *conditions: Any) -> FromClause:
        found = select(TABLE.c.node, TABLE.c.run_id)
        found = found.where(TABLE.c.project_id == project, TABLE.c.environment == environment, *conditions)
        return found.order_by(TABLE.c.node, TABLE.c.created_at.desc()).limit(1).lateral()

    first = following(m.Project.id)
    newest = (
        select(m.Project.id.label("project_id"), first.c.node, first.c.run_id)
        .join(first, true())
        .where(m.Project.id.in_(projects))
        .cte("newest", recursive=True)
    )
    after = following(newest.c.project_id, TABLE.c.node > newest.c.node)
    return newest.union_all(select(newest.c.project_id, after.c.node, after.c.run_id).join(after, true()))


def checks_of(newest: CTE, *columns: Any) -> Select[*tuple[Any, ...]]:
    """The results of the run that checked a dataset last.

    As a lateral query with an offset, Postgres looks them up for each dataset. It would read the whole table otherwise,
    because it takes the recursive query for much longer than it is.
    """
    return select(*columns).where(TABLE.c.run_id == newest.c.run_id, TABLE.c.node == newest.c.node)


async def checks_latest(session: Session, project: m.Project, environment: str) -> dict[str, list[CheckResult]]:
    """The results of the newest run of every dataset."""
    newest = checks_newest([project.id], environment)
    results = checks_of(newest, *SHOWN).order_by(TABLE.c.index).offset(0).lateral()
    rows = (await session.execute(select(results).select_from(newest.join(results, true())))).all()
    found: dict[str, list[CheckResult]] = defaultdict(list)
    for result in msgspec.convert(rows, list[CheckResult], from_attributes=True):
        found[result.node].append(result)
    return found


async def checks_warned(session: Session, run: m.Run) -> list[m.CheckResult]:
    """The checks that failed in a run without stopping anything."""
    found = select(m.CheckResult).where(
        m.CheckResult.run_id == run.id, m.CheckResult.severity == "warn", m.CheckResult.status == "failed"
    )
    return list(await session.scalars(found.order_by(m.CheckResult.node, m.CheckResult.index)))


async def check_history(
    session: Session, project: m.Project, environment: str, *, node: str = "", days: int = 30
) -> list[CheckResult]:
    statement = select(*SHOWN).where(
        TABLE.c.project_id == project.id,
        TABLE.c.environment == environment,
        TABLE.c.created_at >= now() - timedelta(days=days),
    )
    if node:
        statement = statement.where(TABLE.c.node == node)
    rows = (await session.execute(statement.order_by(TABLE.c.created_at))).all()
    return msgspec.convert(rows, list[CheckResult], from_attributes=True)
