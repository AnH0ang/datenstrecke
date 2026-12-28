from sqlalchemy.dialects.postgresql import insert

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.runs.schemas import PoolInput
from datenstrecke.server.integrations import temporal
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

BUILT_IN_POOLS = {temporal.DEFAULT: "Builds", temporal.INTERACTIVE: "Previews, checks and notebooks"}


class PoolService(BaseService[m.Pool], model=m.Pool):
    async def setup(self) -> None:
        values = [{"name": name, "description": description} for name, description in BUILT_IN_POOLS.items()]
        await self.session.execute(insert(m.Pool).values(values).on_conflict_do_nothing())

    async def define(self, data: PoolInput) -> None:
        values = {"description": data.description}
        await self.session.execute(
            insert(m.Pool)
            .values(name=data.name, **values)
            .on_conflict_do_update(index_elements=["name"], set_={**values, "updated_at": now()})
        )

    async def remove(self, pool: m.Pool) -> None:
        if pool.name in BUILT_IN_POOLS:
            raise ApplicationError("Every installation needs this pool", code="built_in_pool")
        await self.session.delete(pool)
        await self.session.flush()
