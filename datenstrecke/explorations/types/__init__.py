"""Questions about rows that are not part of a flow, one per file. An exploration is one class, named by its `type`."""

from datenstrecke.core.family import members_load
from datenstrecke.explorations.types.base import BaseExploration

__all__ = ["BaseExploration"]

members_load(__name__, __path__)
