from collections.abc import Sequence
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter
from pydantic_ai.conversation_store import (
    ConversationConflict,
    ConversationEntry,
    ConversationRecord,
    ConversationStore,
)
from sqlalchemy import Select, delete, select

from datenstrecke.server import config
from datenstrecke.server.db import models as m

RECORD = TypeAdapter(ConversationRecord)
ENTRY = TypeAdapter(ConversationEntry)


class DatabaseStore(ConversationStore):
    """The conversations of one person about one project, for Pydantic AI.

    A model can write for minutes, so each access has a session of its own, and none is held in between.
    """

    def __init__(self, *, project: m.Project, user: m.User) -> None:
        self.project, self.user = project, user

    async def read_record(self, conversation_id: str) -> ConversationRecord | None:
        async with config.alchemy.open(direct=True) as session:
            found = await session.scalar(self.mine(m.Conversation.record).where(m.Conversation.id == conversation_id))
        return RECORD.validate_json(found) if found else None

    async def read_records(self, *, scope: str | None = None, limit: int | None = None) -> Sequence[ConversationRecord]:
        newest = self.mine(m.Conversation.record).order_by(m.Conversation.updated_at.desc()).limit(limit)
        async with config.alchemy.open(direct=True) as session:
            return [RECORD.validate_json(record) for record in await session.scalars(newest)]

    async def read_entry(self, entry_id: str) -> ConversationEntry:
        async with config.alchemy.open(direct=True) as session:
            found = await session.scalars(
                self.mine(m.Message.content)
                .join(m.Message, m.Message.conversation_id == m.Conversation.id)
                .where(m.Message.id == entry_id)
            )
            return ENTRY.validate_json(found.one())

    async def read_history(self, head_id: str | None, *, limit: int | None = None) -> list[ConversationEntry]:
        """All entries up to the newest one, in one query and not in one for each."""
        head = select(m.Message.conversation_id).where(m.Message.id == head_id).scalar_subquery()
        async with config.alchemy.open(direct=True) as session:
            rows = await session.execute(
                self.mine(m.Message.id, m.Message.content)
                .join(m.Message, m.Message.conversation_id == m.Conversation.id)
                .where(m.Conversation.id == head)
            )
            messages = {str(id): content for id, content in rows}
        found: list[ConversationEntry] = []
        at = head_id
        while at in messages and (limit is None or len(found) < limit):
            found.append(ENTRY.validate_json(messages[at]))
            at = found[-1].parent_id
        return found[::-1]

    async def write_record(
        self,
        record: ConversationRecord,
        *,
        new_entries: Sequence[ConversationEntry] = (),
        expected_revision: str | None,
    ) -> None:
        id = UUID(record.conversation_id)
        async with config.alchemy.open() as session:
            stored = await session.get(m.Conversation, id, with_for_update=True)
            mine = stored is None or (stored.project_id, stored.user_id) == (self.project.id, self.user.id)
            if not mine or (stored.revision if stored else None) != expected_revision:
                raise ConversationConflict(record.conversation_id)
            conversation = stored or m.Conversation(id=id, project_id=self.project.id, user_id=self.user.id)
            conversation.revision, conversation.record = record.revision, RECORD.dump_json(record).decode()
            session.add(conversation)
            await session.flush()
            session.add_all(
                m.Message(
                    id=UUID(entry.id),
                    conversation_id=id,
                    parent_id=UUID(entry.parent_id) if entry.parent_id else None,
                    content=ENTRY.dump_json(entry).decode(),
                )
                for entry in new_entries
            )
            await session.commit()

    async def delete_record(self, conversation_id: str, *, expected_revision: str) -> None:
        async with config.alchemy.open() as session:
            deleted = await session.scalar(
                delete(m.Conversation)
                .where(
                    m.Conversation.id == conversation_id,
                    m.Conversation.revision == expected_revision,
                    m.Conversation.project_id == self.project.id,
                    m.Conversation.user_id == self.user.id,
                )
                .returning(m.Conversation.id)
            )
            if deleted is None:
                raise ConversationConflict(conversation_id)
            await session.commit()

    def mine(self, *columns: Any) -> Select[*tuple[Any, ...]]:
        return (
            select(*columns)
            .select_from(m.Conversation)
            .where(m.Conversation.project_id == self.project.id, m.Conversation.user_id == self.user.id)
        )
