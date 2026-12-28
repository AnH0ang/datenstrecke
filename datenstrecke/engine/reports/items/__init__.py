"""What a report is made of, one kind per file. An item is one class, named by its `type`."""

from datenstrecke.engine.family import members_load
from datenstrecke.engine.reports.items.base import BaseItem

__all__ = ["BaseItem"]

members_load(__name__, __path__)
