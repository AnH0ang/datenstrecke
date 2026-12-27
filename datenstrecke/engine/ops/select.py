from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.pick import Chosen


class Select(BaseBuiltOp):
    select: Chosen = Field(description="Columns to keep, in order")

    def build(self, kit: Kit) -> Any:
        return kit.lf.select(kit.names(self.select))
