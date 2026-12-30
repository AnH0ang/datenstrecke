from typing import Any

from pydantic import Field

from datenstrecke.ops.base import BaseBuiltOp
from datenstrecke.ops.fields import Column
from datenstrecke.ops.kit import Kit
from datenstrecke.ops.pick import Pick


class DropNulls(BaseBuiltOp):
    drop_nulls: list[Column] | Pick = Field(description="Columns to test. Empty means all columns")

    def build(self, kit: Kit) -> Any:
        return kit.lf.drop_nulls(kit.names(self.drop_nulls) or None)
