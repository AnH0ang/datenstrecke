"""Who asks, and what they may do. Both come from one query, so that no check needs another one."""

from fnmatch import fnmatchcase
from functools import lru_cache
from typing import Any
from uuid import UUID

import msgspec
from sqlalchemy import ColumnElement, Select, Text, cast, func, or_, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.scopes import ENVIRONMENT_SCOPES, Scope


@lru_cache(maxsize=4096)
def scope_matches(scope: str, pattern: str) -> bool:
    return fnmatchcase(scope, pattern)


class Grant(msgspec.Struct, array_like=True, frozen=True):
    """One role that somebody has, directly or through a group."""

    project_id: UUID | None
    """None is the instance, which counts in every project."""
    project: str | None
    environments: str
    scopes: tuple[str, ...]

    def counts(self, project: str, environment: str) -> bool:
        """Whether it counts in a place. An empty environment stands for any."""
        here = self.project is None or self.project == project
        return here and (not environment or self.environments in ("all", "prod" if environment == m.PROD else "dev"))


class Principal(msgspec.Struct):
    """A person or a service account, with the token that signed the request, if there was one."""

    user: m.User
    grants: list[Grant]
    token: m.Token | None = None

    def patterns(self, project: str, environment: str) -> set[str]:
        """Scope patterns on the instance and on the project, for one environment."""
        return {scope for grant in self.grants if grant.counts(project, environment) for scope in grant.scopes}

    def holds(self, scope: str, project: str = "", environment: str = "") -> bool:
        """Whether a scope is granted. This is the only place that decides it."""
        if not self.user.is_active or not self.token_allows(scope, project):
            return False
        # A scope that does not depend on the environment counts wherever the role is bound.
        where = environment if scope in ENVIRONMENT_SCOPES else ""
        return any(scope_matches(scope, pattern) for pattern in self.patterns(project, where))

    def token_allows(self, scope: str, project: str) -> bool:
        if self.token is None:
            return True
        return self.token.project.slug == project and any(scope_matches(scope, item) for item in self.token.scopes)

    def scopes(self, project: str, environment: str) -> list[str]:
        """Every single scope that the user has, with patterns written out."""
        everywhere, here = self.patterns(project, ""), self.patterns(project, environment)
        return [
            scope
            for scope in Scope
            if any(scope_matches(scope, item) for item in (here if scope in ENVIRONMENT_SCOPES else everywhere))
        ]

    def projects(self, scope: str, environment: str = "") -> ColumnElement[bool]:
        """The condition that a project fulfils in which `holds` says yes."""
        if not self.user.is_active:
            return m.Project.id.in_([])
        if self.token:
            allowed = self.holds(scope, self.token.project.slug, environment)
            return m.Project.id.in_([self.token.project_id] if allowed else [])
        where = environment if scope in ENVIRONMENT_SCOPES else ""
        held = {
            grant.project_id
            for grant in self.grants
            if grant.counts(grant.project or "", where) and any(scope_matches(scope, item) for item in grant.scopes)
        }
        return m.Project.id.is_not(None) if None in held else m.Project.id.in_(held)


def grants_query() -> Any:
    """The roles of the user of the query around it, as one JSON text."""
    groups = select(m.membership.c.group_id).where(m.membership.c.user_id == m.User.id)
    each = func.jsonb_build_array(m.RoleBinding.project_id, m.Project.slug, m.RoleBinding.environments, m.Role.scopes)
    return (
        select(cast(func.coalesce(func.jsonb_agg(each), func.jsonb_build_array()), Text))
        .select_from(m.RoleBinding)
        .join(m.Role)
        .outerjoin(m.Project)
        .where(or_(m.RoleBinding.user_id == m.User.id, m.RoleBinding.group_id.in_(groups)))
        .correlate(m.User)
        .scalar_subquery()
    )


async def principal_read(session: Session, statement: Select[*tuple[Any, ...]]) -> Principal | None:
    """The user that a statement finds, with everything that they may do. A token can come second."""
    row = (await session.execute(statement.add_columns(grants_query()))).first()
    if row is None:
        return None
    user, *token, grants = row
    return Principal(user, msgspec.json.decode(grants, type=list[Grant]), *token)


async def principal_of(session: Session, user: m.User) -> Principal:
    """What a user may do who is not the one who asks."""
    found = await principal_read(session, select(m.User).where(m.User.id == user.id))
    return found or Principal(user=user, grants=[])
