from __future__ import annotations

from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid7

from sqlalchemy import (
    BigInteger,
    Column,
    ColumnElement,
    ForeignKey,
    Identity,
    Integer,
    String,
    Table,
    UniqueConstraint,
    case,
    func,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import Base, now
from datenstrecke.server.db.types import Moment, owned

if TYPE_CHECKING:
    from datenstrecke.server.db.models.project import Project

UserKind = Literal["person", "service"]

membership = Table(
    "users_user_groups",
    Base.metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", ForeignKey("users_user.id", ondelete="CASCADE"), nullable=False),
    Column("group_id", ForeignKey("auth_group.id", ondelete="CASCADE"), nullable=False, index=True),
    UniqueConstraint("user_id", "group_id", name="user_group"),
)


class Group(Base):
    """A group of the identity provider."""

    __tablename__ = "auth_group"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)


class User(Base):
    """A person from the identity provider, or a service account of one project."""

    __tablename__ = "users_user"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    username: Mapped[str] = mapped_column(String(150), unique=True)
    email: Mapped[str] = mapped_column(String(254), default="")
    first_name: Mapped[str] = mapped_column(String(150), default="")
    last_name: Mapped[str] = mapped_column(String(150), default="")
    password: Mapped[str] = mapped_column(String(128), deferred=True)
    kind: Mapped[UserKind] = mapped_column(String(16), default="person")
    is_active: Mapped[bool] = mapped_column(default=True)
    project_id: Mapped[UUID | None] = owned("projects_project.id", index=True)
    date_joined: Mapped[Moment] = mapped_column(default=now)
    last_login: Mapped[Moment | None]

    project: Mapped[Project | None] = relationship(foreign_keys=[project_id], lazy="raise")
    groups: Mapped[list[Group]] = relationship(secondary=membership, order_by=Group.name, lazy="raise")

    @hybrid_property
    def label(self) -> str:
        """What other people know the account by."""
        if self.kind == "service":
            return self.first_name
        return f"{self.first_name} {self.last_name}".strip() or self.email or self.username

    @label.inplace.expression
    @classmethod
    def label_sql(cls) -> ColumnElement[str]:
        name = func.trim(cls.first_name + " " + cls.last_name)
        return case(
            (cls.kind == "service", cls.first_name),
            else_=func.coalesce(func.nullif(name, ""), func.nullif(cls.email, ""), cls.username),
        )

    @property
    def built_in(self) -> bool:
        """Whether it is the account that triggers run as, which every project has."""
        return self.username.endswith("+trigger")
