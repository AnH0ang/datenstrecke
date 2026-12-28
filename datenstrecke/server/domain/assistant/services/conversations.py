from uuid import UUID

from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.assistant import schemas as s
from datenstrecke.server.lib.service import BaseService


class ConversationService(BaseService[m.Conversation], model=m.Conversation):
    """What somebody and the assistant said to each other. Nobody else can read it."""

    async def latest(self, project: m.Project, user: m.User) -> s.Conversation:
        """The conversation that somebody goes on with, also in another browser."""
        conversation = await self.session.scalar(
            select(m.Conversation)
            .where(m.Conversation.project_id == project.id, m.Conversation.user_id == user.id)
            .order_by(m.Conversation.updated_at.desc())
            .limit(1)
        )
        if conversation is None:
            return s.Conversation(None, [])
        from pydantic_ai.ui.vercel_ai import VercelAIAdapter

        from datenstrecke.server.domain.assistant.store import RECORD, DatabaseStore

        head = RECORD.validate_json(conversation.record).head_id
        entries = await DatabaseStore(project=project, user=user).read_history(head)
        shown = VercelAIAdapter.dump_messages([entry.message for entry in entries], sdk_version=7)
        messages = [message.model_dump(mode="json", by_alias=True, exclude_none=True) for message in shown]
        return s.Conversation(conversation.id, messages)

    async def remove(self, project: m.Project, user: m.User, conversation: UUID) -> None:
        found = await self.get_one(id=conversation, project_id=project.id, user_id=user.id)
        await self.session.delete(found)
        await self.session.flush()
