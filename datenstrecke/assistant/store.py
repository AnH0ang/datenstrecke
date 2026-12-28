from collections.abc import Sequence

from django.db import transaction
from django.db.models import QuerySet
from pydantic import TypeAdapter
from pydantic_ai.conversation_store import (
    ConversationConflict,
    ConversationEntry,
    ConversationRecord,
    ConversationStore,
)

from datenstrecke.assistant.models import Conversation, Message
from datenstrecke.assistant.relay import Relay
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User

RECORD = TypeAdapter(ConversationRecord)
ENTRY = TypeAdapter(ConversationEntry)


class DatabaseStore(ConversationStore):
    """The conversations of one person about one project, for Pydantic AI."""

    def __init__(self, *, project: Project, user: User, relay: Relay, title: str, sees_rows: bool) -> None:
        self.project, self.user, self.relay = project, user, relay
        self.title = title
        """For a conversation that has none."""
        self.sees_rows = sees_rows

    async def read_record(self, conversation_id: str) -> ConversationRecord | None:
        def read() -> ConversationRecord | None:
            found = self.conversations().filter(id=conversation_id).first()
            return RECORD.validate_json(found.record) if found else None

        return await self.relay.outside(read)

    async def read_records(self, *, scope: str | None = None, limit: int | None = None) -> Sequence[ConversationRecord]:
        def read() -> list[ConversationRecord]:
            return [RECORD.validate_json(item.record) for item in self.conversations().order_by("-updated_at")[:limit]]

        return await self.relay.outside(read)

    async def read_entry(self, entry_id: str) -> ConversationEntry:
        messages = Message.objects.filter(conversation__in=self.conversations())
        return ENTRY.validate_json(await self.relay.outside(lambda: messages.get(id=entry_id).content))

    async def read_history(self, head_id: str | None, *, limit: int | None = None) -> list[ConversationEntry]:
        """All entries up to the newest one, in one query and not in one for each."""

        def read() -> dict[str, Message]:
            head = Message.objects.filter(conversation__in=self.conversations(), id=head_id).first()
            return {str(item.id): item for item in head.conversation.messages.all()} if head else {}

        messages, found, at = await self.relay.outside(read), [], head_id
        while at and (limit is None or len(found) < limit):
            found.append(ENTRY.validate_json(messages[at].content))
            at = found[-1].parent_id
        return found[::-1]

    async def write_record(
        self,
        record: ConversationRecord,
        *,
        new_entries: Sequence[ConversationEntry] = (),
        expected_revision: str | None,
    ) -> None:
        @transaction.atomic
        def write() -> None:
            id = record.conversation_id
            stored = (
                Conversation.objects.select_for_update(of=["self"])
                .select_related("project", "user")
                .filter(id=id)
                .first()
            )
            mine = stored is None or (stored.project, stored.user) == (self.project, self.user)
            if not mine or (stored.revision if stored else None) != expected_revision:
                raise ConversationConflict(id)
            conversation = stored or Conversation(id=id, project=self.project, user=self.user)
            conversation.title = conversation.title or self.title
            conversation.sees_rows = conversation.sees_rows or self.sees_rows
            conversation.revision, conversation.record = record.revision, RECORD.dump_json(record).decode()
            conversation.save()
            Message.objects.bulk_create(
                Message(
                    id=entry.id,
                    conversation=conversation,
                    parent_id=entry.parent_id,
                    content=ENTRY.dump_json(entry).decode(),
                )
                for entry in new_entries
            )

        await self.relay.outside(write)

    async def delete_record(self, conversation_id: str, *, expected_revision: str) -> None:
        def delete() -> None:
            found = self.conversations().filter(id=conversation_id, revision=expected_revision)
            if not found.delete()[0]:
                raise ConversationConflict(conversation_id)

        await self.relay.outside(delete)

    def conversations(self) -> QuerySet[Conversation]:
        return Conversation.objects.filter(project=self.project, user=self.user)
