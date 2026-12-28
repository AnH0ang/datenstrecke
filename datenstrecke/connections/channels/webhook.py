from typing import Any

from datenstrecke.connections.channels.base import BaseWebhookKind, Message


class Webhook(BaseWebhookKind):
    """Any program that takes JSON."""

    name = "webhook"

    def body(self, message: Message) -> dict[str, Any]:
        return {"title": message.title, "text": message.text, "link": message.link, **message.event}
