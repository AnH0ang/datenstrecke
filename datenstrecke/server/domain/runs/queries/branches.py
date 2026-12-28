from litestar.concurrency import sync_to_thread
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import array

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.schemas import Branch, Commit
from datenstrecke.server.integrations import repositories


async def branches_read(session: Session, project: m.Project) -> list[Branch]:
    """Every branch, and what its environment holds."""
    branches = await sync_to_thread(repositories.branch_list, project.slug)
    names = [m.environment_of(branch.name) for branch in branches]
    place = func.unnest(array(names)).table_valued("name").render_derived(name="place")
    # The newest run that built something says when that was.
    done = (m.NodeExecution.status.not_in(m.IDLE), m.NodeExecution.finished_at.is_not(None))
    newest = (
        select(m.Run.id)
        .where(
            m.Run.project_id == project.id,
            m.Run.environment == place.c.name,
            exists().where(m.NodeExecution.run_id == m.Run.id, *done),
        )
        .order_by(m.Run.created_at.desc())
        .limit(1)
        .correlate(place)
        .scalar_subquery()
    )
    built = (
        select(func.max(m.NodeExecution.finished_at))
        .where(m.NodeExecution.run_id == newest, *done)
        .correlate(place)
        .scalar_subquery()
    )
    size = (
        select(func.sum(m.Snapshot.size))
        .where(m.Snapshot.project_id == project.id, m.Snapshot.environment == place.c.name)
        .scalar_subquery()
    )
    rows = await session.execute(select(place.c.name, func.coalesce(size, 0).label("size"), built.label("at")))
    held = {row.name: row for row in rows}
    return [
        Branch(
            name=branch.name,
            environment=environment,
            protected=branch.name == m.MAIN,
            commit=Commit.of(branch.commit),
            ahead=branch.ahead,
            behind=branch.behind,
            storage=int(held[environment].size),
            last_built_at=held[environment].at,
        )
        for branch, environment in zip(branches, names, strict=True)
    ]
