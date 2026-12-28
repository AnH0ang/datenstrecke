from uuid import UUID

from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access import schemas as s
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import ENVIRONMENT_SCOPES, INSTANCE_SCOPES, Scope
from datenstrecke.server.domain.access.services.roles import RoleService
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted

SCOPES = [
    s.ScopeInfo(scope.value, scope.label, scope in ENVIRONMENT_SCOPES, scope in INSTANCE_SCOPES) for scope in Scope
]


class RoleController(Controller):
    path = "/roles"
    tags = ["access"]
    dependencies = {"roles": Provide(RoleService, sync_to_thread=False)}

    @get()
    async def role_list(self, roles: RoleService) -> s.RoleList:
        """Every role and every scope. Signing in is enough, because roles are no secret."""
        return s.RoleList([s.Role.of(role) for role in await roles.offered(instance=True)], SCOPES)

    @post("/create", guards=[Requires(Scope.ROLE_WRITE)])
    async def role_create(
        self, data: s.RoleInput, roles: RoleService, principal: Principal, db_session: Session
    ) -> s.Role:
        """Define a role as a set of scopes. The caller has to hold each of them on the instance."""
        role = await roles.define(data, actor=principal)
        await db_session.commit()
        return s.Role.of(role)

    @post("/{role:uuid}/update", guards=[Requires(Scope.ROLE_WRITE)])
    async def role_update(
        self, role: UUID, data: s.RoleInput, roles: RoleService, principal: Principal, db_session: Session
    ) -> s.Role:
        """Change the name, description and scopes of a role for everybody who has it. Preset roles cannot be edited."""
        updated = await roles.define(data, actor=principal, role=await roles.get_one(id=role))
        await db_session.commit()
        return s.Role.of(updated)

    @post("/{role:uuid}/delete", guards=[Requires(Scope.ROLE_WRITE)])
    async def role_delete(self, role: UUID, roles: RoleService, db_session: Session) -> Deleted:
        """Delete a role that nobody has any more. Preset roles cannot be deleted."""
        await roles.remove(await roles.get_one(id=role))
        await db_session.commit()
        return Deleted()
