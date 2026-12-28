from uuid import UUID

from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.runs import schemas as s
from datenstrecke.server.domain.runs.queries.inbox import inbox_read
from datenstrecke.server.domain.runs.queries.pools import pools_read
from datenstrecke.server.domain.runs.queries.system import system_read
from datenstrecke.server.domain.runs.services.pools import PoolService
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class InstanceController(Controller):
    """What belongs to no single project."""

    tags = ["runs"]
    dependencies = {"pools": Provide(PoolService, sync_to_thread=False)}

    @get("/inbox")
    async def inbox_list(self, principal: Principal, db_session: Session) -> s.Inbox:
        """Approvals that wait for the caller, and what is broken in `prod`."""
        return s.Inbox(await inbox_read(db_session, principal))

    @get("/instance/system", guards=[Requires(Scope.INSTANCE_ADMIN)])
    async def system_get(self, db_session: Session) -> s.System:
        """The version of the installation, where it stores snapshots, and how many snapshots and runs it holds."""
        return await system_read(db_session)

    @get("/pools")
    async def pool_list(self, db_session: Session) -> s.PoolList:
        """Pools with their workers. Every form with a pool field needs the names."""
        return s.PoolList(await pools_read(db_session))

    @post("/pools/set", guards=[Requires(Scope.POOL_WRITE)])
    async def pool_set(self, data: s.PoolInput, pools: PoolService, db_session: Session) -> s.PoolText:
        """Add a pool, or change the description of one. The workers that serve it are started separately."""
        await pools.define(data)
        await db_session.commit()
        return s.PoolText(data.name, data.description)

    @post("/pools/{pool:uuid}/delete", guards=[Requires(Scope.POOL_WRITE)])
    async def pool_delete(self, pool: UUID, pools: PoolService, db_session: Session) -> Deleted:
        """Take a pool off the list, which stops none of its workers. The two built-in pools cannot be deleted."""
        await pools.remove(await pools.get_one(id=pool))
        await db_session.commit()
        return Deleted()
