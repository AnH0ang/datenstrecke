from __future__ import annotations

from typing import TYPE_CHECKING, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import JsonList, Label, Name, needed, owned
from datenstrecke.server.domain.access.scopes import INSTANCE_SCOPES

if TYPE_CHECKING:
    from datenstrecke.server.db.models.project import Project
    from datenstrecke.server.db.models.user import Group, User

Environments = Literal["all", "prod", "dev"]


class Role(BaseModel):
    """A named set of scopes. A scope may be a pattern with *, such as `dataset:*`."""

    __tablename__ = "access_role"

    name: Mapped[Name] = mapped_column(unique=True)
    description: Mapped[Label]
    scopes: Mapped[JsonList]
    preset: Mapped[bool] = mapped_column(default=False)

    @property
    def instance(self) -> bool:
        """Whether it holds a scope that only exists on the instance."""
        return "*" in self.scopes or not INSTANCE_SCOPES.isdisjoint(self.scopes)


class RoleBinding(BaseModel):
    """Gives a role to a user or a group, on one project or on the instance."""

    __tablename__ = "access_rolebinding"
    __table_args__ = (
        CheckConstraint("(user_id IS NULL) <> (group_id IS NULL)", name="binding_one_principal"),
        UniqueConstraint(
            "role_id",
            "user_id",
            "group_id",
            "project_id",
            "environments",
            name="binding_unique",
            postgresql_nulls_not_distinct=True,
        ),
    )

    role_id: Mapped[UUID] = needed("access_role.id")
    user_id: Mapped[UUID | None] = owned("users_user.id", index=True)
    group_id: Mapped[int | None] = owned("auth_group.id", index=True)
    project_id: Mapped[UUID | None] = owned("projects_project.id", index=True)
    environments: Mapped[Environments] = mapped_column(String(8), default="all")

    role: Mapped[Role] = relationship(lazy="raise")
    user: Mapped[User | None] = relationship(lazy="raise")
    group: Mapped[Group | None] = relationship(lazy="raise")
    project: Mapped[Project | None] = relationship(lazy="raise")

    @property
    def kind(self) -> str:
        return self.user.kind if self.user else "group"

    @property
    def principal_id(self) -> str:
        return str(self.user_id or self.group_id)

    @property
    def name(self) -> str:
        return self.user.label if self.user else self.group.name if self.group else ""

    @property
    def email(self) -> str:
        return self.user.email if self.user else ""

    @property
    def role_name(self) -> str:
        return self.role.name
