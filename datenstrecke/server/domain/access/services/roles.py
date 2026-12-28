from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import Principal, scope_matches
from datenstrecke.server.domain.access.schemas import RoleInput
from datenstrecke.server.domain.access.scopes import ENVIRONMENT_SCOPES, PRESET_ROLES, Scope
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService


class RoleService(BaseService[m.Role], model=m.Role):
    """Sets of scopes that can be given to somebody."""

    async def setup(self) -> None:
        """Write the preset roles as this version defines them."""
        for name, (description, scopes) in PRESET_ROLES.items():
            values: dict[str, Any] = {"description": description, "scopes": scopes, "preset": True}
            await self.session.execute(
                insert(m.Role).values(name=name, **values).on_conflict_do_update(index_elements=["name"], set_=values)
            )

    async def offered(self, *, instance: bool = False) -> list[m.Role]:
        """Roles that can be given. Instance roles hold a scope that only exists there."""
        found = await self.session.scalars(
            select(m.Role).where(m.Role.name != "trigger").order_by(m.Role.preset.desc(), m.Role.created_at)
        )
        return [role for role in found if instance or not role.instance]

    async def define(self, data: RoleInput, *, actor: Principal, role: m.Role | None = None) -> m.Role:
        """Create a role, or replace what one says."""
        scopes_check(data.scopes)
        grant_check(actor, data.scopes)
        if role and role.preset:
            raise ApplicationError("Preset roles cannot be edited", code="preset_role")
        role = role or m.Role(preset=False)
        if await self.exists(m.Role.name == data.name, m.Role.id != role.id):
            raise ApplicationError(f"There is a role {data.name} already", code="unique", attr="name")
        role.name, role.description, role.scopes = data.name, data.description, data.scopes
        return await self.save(role)

    async def remove(self, role: m.Role) -> None:
        if role.preset:
            raise ApplicationError("Preset roles cannot be deleted", code="preset_role")
        if await self.session.scalar(select(m.RoleBinding.id).where(m.RoleBinding.role_id == role.id).limit(1)):
            raise ApplicationError("The role is still in use. Remove its bindings first", code="role_in_use")
        await self.session.delete(role)
        await self.session.flush()


def scopes_check(scopes: list[str]) -> None:
    unknown = [scope for scope in scopes if not any(scope_matches(known, scope) for known in Scope)]
    if unknown:
        raise ApplicationError(f"Unknown scope {unknown[0]}", code="unknown_scope")


def grant_check(actor: Principal, scopes: list[str], *, project: str = "", environments: str = "all") -> None:
    """A caller can grant only scopes the caller holds."""
    everywhere = actor.patterns(project, "")
    for kind in ("prod", "dev") if environments == "all" else (environments,):
        held = actor.patterns(project, kind)
        for scope in scopes:
            patterns = held if scope in ENVIRONMENT_SCOPES else everywhere
            if scope not in held and not any(scope_matches(scope, pattern) for pattern in patterns):
                raise ApplicationError(f"You do not hold {scope}, so you cannot grant it", code="grant_ceiling")
