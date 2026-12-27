from typing import Any

from pydantic import Field, PositiveInt

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, Order
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.order import order_read


class Best(BaseSpec):
    rows: PositiveInt = Field(description="How many rows of each group to keep")
    by: list[Column] = Field(default=[], description="Columns that form a group. Empty takes all rows as one")
    order: Order = Field(min_length=1, description="What comes first")


class Top(BaseBuiltOp):
    top: Best = Field(description="Keeps the first rows of each group")

    def build(self, kit: Kit) -> Any:
        by = self.top.by
        order, options = order_read([*by, *self.top.order])
        rows = kit.lf.sort(order, **options)
        return rows.filter(kit.pl.int_range(kit.pl.len()).over(by) < self.top.rows) if by else rows.head(self.top.rows)
