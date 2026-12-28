from typing import Literal

from pydantic import BaseModel

from datenstrecke.engine.explorations.base import BaseExploration, Found
from datenstrecke.engine.workspace import Workspace


class Exported(BaseModel):
    columns: list[str]


class Export(BaseExploration):
    """All rows, as a file to download."""

    type: Literal["export"] = "export"

    def explore(self, workspace: Workspace) -> Found:
        frame = self.frame(workspace)
        return Found(Exported(columns=frame.collect_schema().names()), plan=frame)
