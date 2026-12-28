from uuid import UUID

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import owned


class Conversation(BaseModel):
    """What one person and the assistant said to each other about a project. Nobody else can read it."""

    __tablename__ = "assistant_conversation"
    __table_args__ = (Index("conversation_newest", "project_id", "user_id", "updated_at"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    user_id: Mapped[UUID] = owned("users_user.id", index=True)
    revision: Mapped[str] = mapped_column(String(64))
    """Changes with every answer, so that two of them cannot overwrite each other."""
    record: Mapped[str] = mapped_column(Text)
    """What Pydantic AI keeps about a conversation besides its messages, as JSON."""


class Message(BaseModel):
    """One message, linked to the one before it. The JSON is that of Pydantic AI."""

    __tablename__ = "assistant_message"

    conversation_id: Mapped[UUID] = owned("assistant_conversation.id", index=True)
    parent_id: Mapped[UUID | None] = owned("assistant_message.id", index=True)
    # Text, because a JSON column of Postgres refuses the character 0, which rows can hold.
    content: Mapped[str] = mapped_column(Text)
