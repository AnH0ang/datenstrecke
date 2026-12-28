from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import BaseModel, now
from datenstrecke.server.db.types import JsonList, Moment, Name, owned

if TYPE_CHECKING:
    from datenstrecke.server.db.models.project import Project
    from datenstrecke.server.db.models.user import User


class Token(BaseModel):
    """A key for the CLI or CI. It carries a subset of its owner's scopes in one project."""

    __tablename__ = "authentication_token"

    user_id: Mapped[UUID] = owned("users_user.id", index=True)
    project_id: Mapped[UUID] = owned("projects_project.id", index=True)
    name: Mapped[Name]
    prefix: Mapped[str] = mapped_column(String(12))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[JsonList]
    expires_at: Mapped[Moment]
    last_used_at: Mapped[Moment | None]

    user: Mapped[User] = relationship(lazy="raise")
    project: Mapped[Project] = relationship(lazy="raise")

    @property
    def expired(self) -> bool:
        return self.expires_at <= now()
