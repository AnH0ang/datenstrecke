"""The ways to the next page of an answer, one per file."""

from datenstrecke.engine.connections.pages.base import BasePages, Page
from datenstrecke.engine.family import members_load

__all__ = ["BasePages", "Page"]

members_load(__name__, __path__)
