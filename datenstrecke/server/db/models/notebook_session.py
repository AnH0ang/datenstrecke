from __future__ import annotations

from typing import TYPE_CHECKING, Literal
from uuid import UUID

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import Commit, Moment, Node, Problem, owned

if TYPE_CHECKING:
    from datenstrecke.server.db.models.project import Project
    from datenstrecke.server.db.models.user import User

SessionStatus = Literal["starting", "running", "stopped", "failed"]
OPEN = ("starting", "running")
"""The states of a session that has not ended."""


class NotebookSession(BaseModel):
    """One marimo edit server. Only its owner reaches it."""

    __tablename__ = "notebooks_notebooksession"

    project_id: Mapped[UUID] = owned("projects_project.id", index=True)
    environment: Mapped[Node]
    path: Mapped[str] = mapped_column(String(300))
    owner_id: Mapped[UUID] = owned("users_user.id", index=True)
    status: Mapped[SessionStatus] = mapped_column(String(16), default="starting")
    address: Mapped[str] = mapped_column(String(128), default="")
    """Host and port of the worker that runs it."""
    error: Mapped[Problem]
    commit: Mapped[Commit]
    seen_at: Mapped[Moment | None]
    ended_at: Mapped[Moment | None]

    project: Mapped[Project] = relationship(lazy="raise")
    owner: Mapped[User] = relationship(lazy="raise")

    @property
    def owner_label(self) -> str:
        return self.owner.label

    @property
    def url(self) -> str:
        return f"/notebooks/{self.id}/"
