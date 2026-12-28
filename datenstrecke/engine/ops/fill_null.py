from typing import Any, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import unset
from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit

FIXED = {None, "zero", "one"}
"""What does not depend on other rows."""


class Fill(BaseChange):
    value: bool | int | float | str | None = None
    strategy: Literal["forward", "backward", "min", "max", "mean", "median", "mode", "zero", "one"] | None = None
    by: list[Column] = Field(
        default=[], exclude_if=unset, description="Columns that form a group. The value comes from the same group"
    )

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if (self.value is None) == (self.strategy is None):
            raise ValueError("Give either value or strategy")
        if self.by and self.strategy in FIXED:
            raise ValueError("by needs a strategy that takes the value from other rows, such as median")
        return self


class FillNull(BaseColumnsOp):
    fill_null: Fill = Field(description="Replaces nulls by a value or a strategy")

    def build(self, kit: Kit) -> Any:
        fill = self.fill_null
        if fill.strategy not in ("median", "mode"):
            return super().build(kit)
        columns, options = kit.names(fill.columns), {"by": fill.by, "suffix": fill.suffix}
        return kit.lf.pipe(kit.ds.fill_typical, columns, fill.strategy, **options)

    def change(self, column: Any, kit: Kit) -> Any:
        fill = self.fill_null
        filled = column.fill_null(strategy=fill.strategy) if fill.strategy else column.fill_null(fill.value)
        return filled.over(fill.by) if fill.by else filled
