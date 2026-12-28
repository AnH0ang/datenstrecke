from typing import Any

from django.db import transaction

from datenstrecke.assistant.models import Conversation

LONGEST = 80
"""Characters of a question in the list of conversations."""


def title_of(messages: list[dict[str, Any]]) -> str:
    """The words of the newest question. What the Studio puts in front of them is not part of it."""
    asked = [message for message in messages if message.get("role") == "user"]
    texts = [str(part.get("text", "")) for part in asked[-1].get("parts", [])] if asked else []
    words = " ".join(" ".join(text for text in texts if not text.startswith("<studio>")).replace("`", "").split())
    return words if len(words) <= LONGEST else f"{words[: LONGEST - 1].rstrip()}…"


@transaction.atomic
def conversation_update(*, conversation: Conversation, title: str) -> Conversation:
    """Give a conversation another name. Its place in the list stays, because nobody said anything in it."""
    conversation.title = title
    conversation.full_clean()
    conversation.save(update_fields=["title"])
    return conversation


@transaction.atomic
def conversation_delete(*, conversation: Conversation) -> None:
    conversation.delete()
