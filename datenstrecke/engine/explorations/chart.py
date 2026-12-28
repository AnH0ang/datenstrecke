from typing import Literal

from datenstrecke.engine.explorations.base import BaseExploration, Found
from datenstrecke.engine.explorations.drawing import Drawing
from datenstrecke.engine.workspace import Workspace


class Chart(BaseExploration, Drawing):
    """The numbers behind one chart."""

    type: Literal["chart"] = "chart"

    def explore(self, workspace: Workspace) -> Found:
        return Found(self.draw(self.frame(workspace)))
