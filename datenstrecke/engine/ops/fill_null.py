from typing import Any, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Fill(BaseChange):
    value: bool | int | float | str | None = None
    strategy: Literal["forward", "backward", "min", "max", "mean", "zero", "one"] | None = None

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if (self.value is None) == (self.strategy is None):
            raise ValueError("Give either value or strategy")
        return self


class FillNull(BaseColumnsOp):
    fill_null: Fill = Field(description="Replaces nulls by a value or a strategy")

    def change(self, column: Any, kit: Kit) -> Any:
        fill = self.fill_null
        return column.fill_null(strategy=fill.strategy) if fill.strategy else column.fill_null(fill.value)
