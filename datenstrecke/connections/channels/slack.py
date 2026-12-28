from typing import Any

from datenstrecke.connections.channels.base import BaseWebhookKind, Message


class Slack(BaseWebhookKind):
    """An incoming webhook of a Slack app."""

    name = "slack"

    def body(self, message: Message) -> dict[str, Any]:
        lines = [f"*{escaped(message.title)}*", escaped(message.text)]
        return {"text": "\n".join([*lines, *([f"<{message.link}|Open in datenstrecke>"] if message.link else [])])}


def escaped(text: str) -> str:
    """Slack reads the text between < and > as a link or as a mention of everybody."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
