from typing import Any

from datenstrecke.connections.channels.base import BaseWebhookKind, Message

LENGTH, LINES = 5_000, 50
"""Teams takes 28 KB, with what the card needs for each line."""


class Teams(BaseWebhookKind):
    """The webhook of a workflow in Microsoft Teams, which posts an adaptive card."""

    name = "teams"

    def body(self, message: Message) -> dict[str, Any]:
        title = {"type": "TextBlock", "text": message.title, "weight": "Bolder", "size": "Medium", "wrap": True}
        # A TextBlock would read the underscores in the name of a step as Markdown.
        lines = [
            {"type": "RichTextBlock", "spacing": "Small", "inlines": [{"type": "TextRun", "text": line}]}
            for line in message.text[:LENGTH].splitlines()[:LINES]
            if line
        ]
        more = {"type": "Action.OpenUrl", "title": "Open in datenstrecke", "url": message.link}
        card = {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "msteams": {"width": "Full"},
            "body": [title, *lines],
            "actions": [more] if message.link else [],
        }
        return {
            "type": "message",
            "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "content": card}],
        }
