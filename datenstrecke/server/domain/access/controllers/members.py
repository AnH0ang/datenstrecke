from uuid import UUID

from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access import schemas as s
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal, principal_of
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.access.services.bindings import RoleBindingService
from datenstrecke.server.domain.access.services.roles import RoleService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


def shown(binding: m.RoleBinding) -> s.RoleBinding:
    return s.RoleBinding.of(binding, role=binding.role_name)


async def members_read(bindings: RoleBindingService, roles: RoleService, project: m.Project | None) -> s.MemberList:
    return s.MemberList(
        bindings=[shown(binding) for binding in await bindings.given(project)],
        principals=await bindings.candidates(project),
        roles=[s.Role.of(role) for role in await roles.offered(instance=project is None)],
    )


class MemberController(Controller):
    """Who works in a project."""

    path = "/projects/{project:str}"
    tags = ["access"]
    dependencies = {
        "bindings": Provide(RoleBindingService, sync_to_thread=False),
        "roles": Provide(RoleService, sync_to_thread=False),
    }

    @get("/members", guards=[Requires(Scope.MEMBER_READ)])
    async def member_list(
        self, current_project: m.Project, bindings: RoleBindingService, roles: RoleService
    ) -> s.MemberList:
        """The roles that were given in a project, everybody who could get one, and the roles to choose from."""
        return await members_read(bindings, roles, current_project)

    @post("/members/create", guards=[Requires(Scope.MEMBER_WRITE)])
    async def member_create(
        self,
        data: s.MemberInput,
        current_project: m.Project,
        bindings: RoleBindingService,
        roles: RoleService,
        principal: Principal,
        db_session: Session,
    ) -> s.RoleBinding:
        """Give a person, a group or a service account a role in a project. The caller has to hold all of its scopes."""
        role = await roles.get_one(id=data.role)
        binding = await bindings.add_member(data, role=role, project=current_project, actor=principal)
        await db_session.commit()
        return shown(binding)

    @post("/members/{binding:uuid}/delete", guards=[Requires(Scope.MEMBER_WRITE)])
    async def member_delete(
        self, binding: UUID, current_project: m.Project, bindings: RoleBindingService, db_session: Session
    ) -> Deleted:
        """Take away a role that was given in a project. The account or the group stays."""
        await bindings.take(await bindings.find(binding, project=current_project))
        await db_session.commit()
        return Deleted()

    @get("/scopes")
    async def scope_list(self, project: str, principal: Principal) -> s.ScopeList:
        """What the caller may do in a project. The Studio disables the rest and names the missing scope."""
        return s.ScopeList(principal.scopes(project, "prod"), principal.scopes(project, "dev"))

    @get("/principals/{principal_id:uuid}/scopes", guards=[Requires(Scope.MEMBER_READ)])
    async def principal_scope_list(self, project: str, principal_id: UUID, db_session: Session) -> s.ScopeList:
        """What a person or a service account may do in a project: in `prod`, and in the environment of a branch."""
        found = await principal_of(db_session, await UserService(db_session).get_one(id=principal_id))
        return s.ScopeList(found.scopes(project, "prod"), found.scopes(project, "dev"))


class InstanceMemberController(Controller):
    """Who has a role that counts in every project."""

    path = "/instance/members"
    tags = ["access"]
    guards = [Requires(Scope.INSTANCE_ADMIN)]
    dependencies = {
        "bindings": Provide(RoleBindingService, sync_to_thread=False),
        "roles": Provide(RoleService, sync_to_thread=False),
    }

    @get()
    async def instance_member_list(self, bindings: RoleBindingService, roles: RoleService) -> s.MemberList:
        """The roles that were given on the instance, everybody who could get one, and the roles to choose from."""
        return await members_read(bindings, roles, None)

    @post("/create")
    async def instance_member_create(
        self,
        data: s.MemberInput,
        bindings: RoleBindingService,
        roles: RoleService,
        principal: Principal,
        db_session: Session,
    ) -> s.RoleBinding:
        """Give a person or a group a role on the instance, where it counts in every project."""
        role = await roles.get_one(id=data.role)
        binding = await bindings.add_member(data, role=role, project=None, actor=principal)
        await db_session.commit()
        return shown(binding)

    @post("/{binding:uuid}/delete")
    async def instance_member_delete(self, binding: UUID, bindings: RoleBindingService, db_session: Session) -> Deleted:
        """Take away a role that was given on the instance, unless no administrator would be left."""
        await bindings.take(await bindings.find(binding, project=None))
        await db_session.commit()
        return Deleted()
