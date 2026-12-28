from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from msgspec import Meta

from datenstrecke.server.db.models.audit_entry import Outcome
from datenstrecke.server.db.models.role import Environments
from datenstrecke.server.lib.pagination import Page
from datenstrecke.server.lib.schema import Input, Output, Slug, Text

Kind = Literal["person", "service", "group"]


class Role(Output):
    id: UUID
    name: str
    description: str
    scopes: list[str]
    preset: bool
    instance: bool


class ScopeInfo(Output):
    """A scope, and where it counts."""

    scope: str
    description: str
    per_environment: bool
    instance_only: bool


class RoleList(Output):
    roles: list[Role]
    scopes: list[ScopeInfo]


class RoleInput(Input):
    name: Slug
    scopes: Annotated[list[Text], Meta(min_length=1)]
    description: Annotated[str, Meta(max_length=200)] = ""


class RoleBinding(Output):
    """A role that was given to somebody."""

    id: UUID
    role: str
    role_id: UUID
    environments: str
    kind: str
    principal_id: str
    name: str
    email: str
    created_at: datetime


class PrincipalInfo(Output):
    """Somebody who can be given a role."""

    id: str
    kind: str
    name: str
    email: str


class MemberList(Output):
    bindings: list[RoleBinding]
    principals: list[PrincipalInfo]
    roles: list[Role]


class MemberInput(Input):
    kind: Kind
    principal: Annotated[
        str,
        Meta(min_length=1, description="An id, or the e-mail address of a person or the name of a group"),
    ]
    role: UUID
    environments: Environments = "all"


class ScopeList(Output):
    """Scopes in `prod`, and in the environment of a branch."""

    prod: list[str]
    dev: list[str]


class AuditEntry(Output):
    id: int
    created_at: datetime
    principal: str
    token: str
    operation: str
    scope: str
    project: str
    environment: str
    target: str
    outcome: Outcome


class AuditPage(Page, kw_only=True):
    results: list[AuditEntry]


class Allowed(Output):
    allowed: bool = True
