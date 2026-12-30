from typing import Literal

from datenstrecke.explorations.types.base import BaseExploration, Found
from datenstrecke.explorations.types.drawing import Drawing
from datenstrecke.runs.workspace import Workspace


class Chart(BaseExploration, Drawing):
    """The numbers behind one chart."""

    type: Literal["chart"] = "chart"

    def explore(self, workspace: Workspace) -> Found:
        return Found(self.draw(self.frame(workspace)))
