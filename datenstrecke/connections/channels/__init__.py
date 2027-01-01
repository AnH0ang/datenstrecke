"""The kinds of channels that a message can go to. A new one is a new file with one class, and an entry in `KINDS`."""

from datenstrecke.connections.channels.base import BaseChannelKind, Message
from datenstrecke.connections.channels.discord import Discord
from datenstrecke.connections.channels.email import Email
from datenstrecke.connections.channels.slack import Slack
from datenstrecke.connections.channels.teams import Teams
from datenstrecke.connections.channels.webhook import Webhook
from datenstrecke.connections.models import Channel

__all__ = ["KINDS", "Message"]

KINDS: dict[str, BaseChannelKind] = {
    Channel.Kind.WEBHOOK: Webhook(),
    Channel.Kind.SLACK: Slack(),
    Channel.Kind.TEAMS: Teams(),
    Channel.Kind.DISCORD: Discord(),
    Channel.Kind.EMAIL: Email(),
}
