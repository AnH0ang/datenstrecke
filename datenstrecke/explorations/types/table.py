from typing import Literal

from datenstrecke.explorations.types.base import BaseExploration, Found
from datenstrecke.explorations.types.listing import Listing
from datenstrecke.runs.workspace import Workspace


class Table(BaseExploration, Listing):
    """The first rows, with totals and shares of all of them."""

    type: Literal["table"] = "table"

    def explore(self, workspace: Workspace) -> Found:
        return Found(*self.read(self.frame(workspace)))
