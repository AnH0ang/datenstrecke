import re
from typing import Any

from datenstrecke.connections.channels.base import BaseWebhookKind, Message


class Discord(BaseWebhookKind):
    """The webhook of a channel in Discord."""

    name = "discord"

    def body(self, message: Message) -> dict[str, Any]:
        card = {"title": message.title[:256], "description": escaped(message.text[:2_000])}
        # Nobody is called, whatever the text of an error says.
        return {"embeds": [{**card, "url": message.link} if message.link else card], "allowed_mentions": {"parse": []}}


def escaped(text: str) -> str:
    """The name of a step can have underscores, which are Markdown for Discord."""
    return re.sub(r"([\\*_~`|>])", r"\\\1", text)
