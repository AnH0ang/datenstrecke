from __future__ import annotations

from typing import Literal
from uuid import UUID

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import JsonDict, Label, Moment, Name, Problem, Secrets, owned

BindingKind = Literal["prod", "dev"]
ChannelKind = Literal["webhook", "slack", "email"]


class Connection(BaseModel):
    """A name that flow files use. Where it leads depends on the environment."""

    __tablename__ = "connections_connection"
    __table_args__ = (UniqueConstraint("project_id", "name", name="connection_name"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    name: Mapped[Name]
    description: Mapped[Label]

    bindings: Mapped[list[Binding]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="Binding.created_at", lazy="raise"
    )


class Binding(BaseModel):
    """What a connection means in `prod`, or in every dev environment."""

    __tablename__ = "connections_binding"
    __table_args__ = (UniqueConstraint("connection_id", "kind", name="binding_kind"),)

    connection_id: Mapped[UUID] = owned("connections_connection.id")
    kind: Mapped[BindingKind] = mapped_column(String(8))
    type: Mapped[str] = mapped_column(String(32))
    config: Mapped[JsonDict]
    secrets: Mapped[Secrets]
    tested_at: Mapped[Moment | None]
    test_error: Mapped[Problem]

    @property
    def secret_names(self) -> list[str]:
        """The secrets that are set. Their values can never be read back."""
        return sorted(self.secrets)


class Channel(BaseModel):
    """Where notifications go. The manifest refers to it by name."""

    __tablename__ = "connections_channel"
    __table_args__ = (UniqueConstraint("project_id", "name", name="channel_name"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    name: Mapped[Name]
    kind: Mapped[ChannelKind] = mapped_column(String(16))
    target: Mapped[Problem]
    """An address that is no secret: the e-mail address, or the host of a webhook."""
    secrets: Mapped[Secrets]
    sent_at: Mapped[Moment | None]
    send_error: Mapped[Problem]
