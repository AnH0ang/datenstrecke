from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.pick import Chosen


class Drop(BaseBuiltOp):
    drop: Chosen = Field(description="Columns to remove")

    def build(self, kit: Kit) -> Any:
        return kit.lf.drop(kit.names(self.drop))
