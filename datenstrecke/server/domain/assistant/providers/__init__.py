"""The kinds of language models that a project can connect. A new one is a new file with one class."""

from datenstrecke.engine.family import members_load
from datenstrecke.server.domain.assistant.providers.base import BaseProvider

members_load(__name__, __path__)

__all__ = ["BaseProvider"]
