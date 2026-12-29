from typing import Any

from pydantic import Field

from datenstrecke.ops.base import BaseBuiltOp
from datenstrecke.ops.kit import Kit
from datenstrecke.ops.pick import Chosen


class Drop(BaseBuiltOp):
    drop: Chosen = Field(description="Columns to remove")

    def build(self, kit: Kit) -> Any:
        return kit.lf.drop(kit.names(self.drop))
