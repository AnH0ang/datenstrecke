from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Scaling(BaseChange):
    method: Literal["standard", "min_max", "robust"] = Field(
        default="standard",
        description="standard gives mean 0 and deviation 1, min_max the range 0 to 1, robust uses median and quartiles",
    )


class Scale(BaseColumnsOp):
    scale: Scaling = Field(description="Brings numbers to a common scale")

    def change(self, column: Any, kit: Kit) -> Any:
        match self.scale.method:
            case "standard":
                return (column - column.mean()) / column.std()
            case "min_max":
                return (column - column.min()) / (column.max() - column.min())
            case "robust":
                return (column - column.median()) / (column.quantile(0.75, "linear") - column.quantile(0.25, "linear"))
