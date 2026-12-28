import asyncio

import msgspec
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.runs.schemas import Pool, Worker
from datenstrecke.server.integrations import temporal
from datenstrecke.server.lib.exceptions import ApplicationError


async def pools_read(session: Session) -> list[Pool]:
    """Pools with their workers, and how many steps they run."""
    pools = list(await session.scalars(select(m.Pool).order_by(m.Pool.name)))
    counted = await session.execute(
        select(m.NodeExecution.pool, func.count().label("steps"))
        .join(m.Run, m.Run.id == m.NodeExecution.run_id)
        .where(m.NodeExecution.status == "running", m.Run.status == "running")
        .group_by(m.NodeExecution.pool)
    )
    busy = {row.pool: row.steps for row in counted}
    # Nobody needs the database while Temporal answers.
    await session.commit()
    found = await asyncio.gather(*(workers_find(pool.name) for pool in pools))
    return [
        Pool(pool.id, pool.name, pool.description, workers is not None, workers or [], busy.get(pool.name, 0))
        for pool, workers in zip(pools, found, strict=True)
    ]


async def workers_find(pool: str) -> list[Worker] | None:
    """None when nobody can tell."""
    try:
        return msgspec.convert(await temporal.pool_workers(pool), list[Worker])
    except ApplicationError:
        return None
