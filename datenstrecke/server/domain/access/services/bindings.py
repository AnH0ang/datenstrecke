from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import Principal, scope_matches
from datenstrecke.server.domain.access.schemas import MemberInput, PrincipalInfo
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.access.services.roles import grant_check
from datenstrecke.server.domain.accounts.providers import sign_up_open
from datenstrecke.server.domain.accounts.services.groups import GroupService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


class RoleBindingService(BaseService[m.RoleBinding], model=m.RoleBinding):
    """Who has which role, in a project or on the instance."""

    async def given(self, project: m.Project | None) -> list[m.RoleBinding]:
        found = await self.session.scalars(
            select(m.RoleBinding)
            .join(m.RoleBinding.role)
            .where(m.RoleBinding.project_id == (project.id if project else None), m.Role.name != "trigger")
            .options(joinedload(m.RoleBinding.role), joinedload(m.RoleBinding.user), joinedload(m.RoleBinding.group))
            .order_by(m.RoleBinding.created_at)
        )
        return list(found)

    async def find(self, binding: UUID, *, project: m.Project | None) -> m.RoleBinding:
        """A binding that can be taken away in a place."""
        return await self.get_one(
            m.RoleBinding.id == binding,
            m.RoleBinding.project_id == (project.id if project else None),
            m.RoleBinding.role.has(m.Role.name != "trigger") if project else m.RoleBinding.project_id.is_(None),
            load=[joinedload(m.RoleBinding.role), joinedload(m.RoleBinding.group)],
        )

    async def candidates(self, project: m.Project | None) -> list[PrincipalInfo]:
        """Everybody who can be given a role: people, groups and the service accounts of a project."""
        users, groups = UserService(self.session), GroupService(self.session)
        accounts = await users.service_accounts(project) if project else []
        return [
            *(PrincipalInfo(str(user.id), user.kind, user.label, user.email) for user in await users.people()),
            *(PrincipalInfo(str(group.id), "group", group.name, "") for group in await groups.every()),
            *(PrincipalInfo(str(user.id), user.kind, user.label, "") for user in accounts),
        ]

    async def add_member(
        self, data: MemberInput, *, role: m.Role, project: m.Project | None, actor: Principal
    ) -> m.RoleBinding:
        """Give a role to somebody. When the role is refused, no account or group is left behind."""
        who = await self.who(data.kind, data.principal, project)
        return await self.give(role, project=project, environments=data.environments, actor=actor, **who)

    async def who(self, kind: str, principal: str, project: m.Project | None) -> dict[str, Any]:
        """An existing principal, or a person or group that has not signed in yet, as an argument of `give`."""
        users, groups = UserService(self.session), GroupService(self.session)
        if kind == "group":
            if principal.isdigit():
                return {"group": await groups.get_one(id=int(principal))}
            return {"group": await groups.ensure(principal)}
        if "@" in principal:
            found = await users.get_one_or_none(email=principal.lower(), kind="person")
            if found is None and sign_up_open():
                # An account without a password would only keep this person from signing up.
                raise ApplicationError(f"{principal} has no account. Ask them to sign up first", code="unknown_person")
            return {"user": found or await users.add_person(email=principal)}
        try:
            wanted = UUID(principal)
        except ValueError as error:
            raise ApplicationError(f"{principal} is no id", attr="principal") from error
        owner = {"project_id": project.id if project else None} if kind == "service" else {}
        return {"user": await users.get_one(id=wanted, kind=kind, **owner)}

    async def give(
        self,
        role: m.Role,
        *,
        project: m.Project | None,
        environments: str = "all",
        actor: Principal | None = None,
        user: m.User | None = None,
        group: m.Group | None = None,
    ) -> m.RoleBinding:
        """Without an actor, it is the server itself that gives the role."""
        if project and role.instance:
            raise ApplicationError(f"{role.name} is a role of the instance", code="instance_role")
        if actor:
            grant_check(actor, role.scopes, project=project.slug if project else "", environments=environments)
        if user and user.project_id and (project is None or user.project_id != project.id):
            raise ApplicationError("A service account belongs to one project")
        keys = {
            "role_id": role.id,
            "user_id": user.id if user else None,
            "group_id": group.id if group else None,
            "project_id": project.id if project else None,
            "environments": environments,
        }
        existing = await self.session.scalar(
            select(m.RoleBinding).filter_by(**keys).options(
                joinedload(m.RoleBinding.role), joinedload(m.RoleBinding.user), joinedload(m.RoleBinding.group)
            )
        )  # fmt: skip
        if existing:
            return existing
        binding = m.RoleBinding(**keys, role=role, user=user, group=group, project=project)
        await self.save(binding)
        logger.info(
            "role granted",
            role=role.name,
            user=str(user.id) if user else None,
            group=group.name if group else None,
            project=project.slug if project else None,
            environments=environments,
        )
        return binding

    async def take(self, binding: m.RoleBinding) -> None:
        if binding.project_id is None and administers(binding.role):
            others = await self.session.scalars(
                select(m.Role)
                .join(m.RoleBinding)
                .where(m.RoleBinding.project_id.is_(None), m.RoleBinding.id != binding.id)
            )
            if not any(administers(role) for role in others):
                raise ApplicationError("This is the last instance administrator", code="last_admin")
        await self.session.delete(binding)
        await self.session.flush()
        logger.info(
            "role revoked",
            role=binding.role.name,
            user=str(binding.user_id) if binding.user_id else None,
            group=str(binding.group_id) if binding.group_id else None,
            project=str(binding.project_id) if binding.project_id else None,
            environments=binding.environments,
        )

    async def make_administrator(self, user: m.User) -> None:
        role = await self.session.scalar(select(m.Role).where(m.Role.name == "instance-admin"))
        assert role, "`setup` writes the roles"
        await self.give(role, project=None, user=user)


def administers(role: m.Role) -> bool:
    return any(scope_matches(Scope.INSTANCE_ADMIN, pattern) for pattern in role.scopes)
