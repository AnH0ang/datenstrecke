"""The kinds of channels that a message can go to. A new one is a new file with one class."""

from datenstrecke.connections.channels.base import BaseChannelKind, Message
from datenstrecke.engine.family import members_load

members_load(__name__, __path__)

__all__ = ["BaseChannelKind", "Message"]
