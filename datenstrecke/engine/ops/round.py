from typing import Any

from pydantic import Field, NonNegativeInt

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Rounding(BaseChange):
    decimals: NonNegativeInt = Field(default=0, description="Digits after the point")


class Round(BaseColumnsOp):
    round: Rounding = Field(description="Rounds numbers")

    def change(self, column: Any, kit: Kit) -> Any:
        return column.round(self.round.decimals, mode="half_away_from_zero")
