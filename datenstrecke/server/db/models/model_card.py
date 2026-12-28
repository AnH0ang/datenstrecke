from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, relationship

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import JsonList, Label, LongText, Node, owned, remembered

if TYPE_CHECKING:
    from datenstrecke.server.db.models.user import User


class ModelNote(BaseModel):
    """What people wrote about one version of a model. It goes when the version goes."""

    __tablename__ = "registry_modelnote"

    snapshot_id: Mapped[UUID] = owned("runs_snapshot.id", unique=True)
    text: Mapped[LongText]
    tags: Mapped[JsonList]
    edited_by_id: Mapped[UUID | None] = remembered("users_user.id")

    edited_by: Mapped[User | None] = relationship(lazy="raise")

    @property
    def editor(self) -> str:
        return self.edited_by.label if self.edited_by else ""


class ModelCard(BaseModel):
    """What only a person can say about a model, whatever its version. The rest of its card is known already."""

    __tablename__ = "registry_modelcard"
    __table_args__ = (UniqueConstraint("project_id", "node", name="model_card_key"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    node: Mapped[Node]
    purpose: Mapped[LongText]
    limitations: Mapped[LongText]
    contact: Mapped[Label]
    edited_by_id: Mapped[UUID | None] = remembered("users_user.id")

    edited_by: Mapped[User | None] = relationship(lazy="raise")

    @property
    def editor(self) -> str:
        return self.edited_by.label if self.edited_by else ""
