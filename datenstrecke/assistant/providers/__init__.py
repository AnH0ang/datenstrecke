"""The kinds of language models that a project can connect. A new one is a new file with one class."""

from datenstrecke.assistant.providers.base import BaseProvider
from datenstrecke.engine.family import members_load

members_load(__name__, __path__)

__all__ = ["BaseProvider"]
