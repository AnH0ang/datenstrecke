from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import (
    Commit,
    EncryptedText,
    LongText,
    Moment,
    Name,
    Node,
    Problem,
    needed,
    owned,
)
from datenstrecke.server.settings import settings_get

if TYPE_CHECKING:
    from datenstrecke.server.db.models.user import User

MAIN = "main"
PROD = "prod"


class Project(BaseModel):
    """A git repository. The unit of collaboration and access."""

    __tablename__ = "projects_project"
    __table_args__ = (
        CheckConstraint("keep_snapshots >= 0", name="keep_snapshots_positive"),
        CheckConstraint("keep_days >= 0", name="keep_days_positive"),
    )

    slug: Mapped[Name] = mapped_column(unique=True)
    description: Mapped[Problem]
    """Copied from the manifest on `main`, so that a list of projects reads no repository."""
    remote_url: Mapped[str] = mapped_column(String(500), default="")
    remote_token: Mapped[str | None] = mapped_column(EncryptedText, deferred=True)
    remote_synced_at: Mapped[Moment | None]
    remote_error: Mapped[Problem]
    keep_snapshots: Mapped[int] = mapped_column(default=5)
    keep_days: Mapped[int] = mapped_column(default=7)
    # Accounts belong to projects and projects are made by accounts, so one of the two comes after both tables.
    created_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users_user.id", ondelete="SET NULL", use_alter=True))

    @property
    def data_folder(self) -> Path:
        """The folder of the project on the server's own volume: uploads and `local` connections."""
        return settings_get().server.data / self.slug


class MergeRequest(BaseModel):
    """Title and description of what a branch brings to `main`. One is open per branch."""

    __tablename__ = "projects_mergerequest"
    __table_args__ = (
        Index(
            "merge_request_one_open",
            "project_id",
            "branch",
            unique=True,
            postgresql_where=text("status::text = 'open'::text"),
        ),
    )

    project_id: Mapped[UUID] = owned("projects_project.id", index=True)
    branch: Mapped[Node]
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[LongText]
    status: Mapped[Literal["open", "merged", "closed"]] = mapped_column(String(8), default="open")
    author_id: Mapped[UUID] = needed("users_user.id")
    merged_by_id: Mapped[UUID | None] = needed("users_user.id")
    merged_commit: Mapped[Commit]

    author: Mapped[User] = relationship(foreign_keys=[author_id], lazy="raise")

    @property
    def author_label(self) -> str:
        return self.author.label


def branch_of(environment: str) -> str:
    """`prod` follows `main`. Every other environment is named after its branch."""
    return MAIN if environment == PROD else environment


def environment_of(branch: str) -> str:
    return PROD if branch == MAIN else branch
