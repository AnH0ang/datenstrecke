from typing import Annotated, Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp, Columns


class Pivoting(BaseSpec):
    on: str = Field(description="The column whose values become columns")
    on_columns: Annotated[list[str | int | bool], Field(min_length=1, description="The values to turn into columns")]
    index: Columns
    values: str
    aggregate: Literal["first", "last", "min", "max", "sum", "mean", "median", "len"] = "first"


class Pivot(BaseOp):
    pivot: Pivoting = Field(description="Turns the values of a column into columns")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        pivot = self.pivot
        return [pivot.on], {
            "on_columns": pivot.on_columns,
            "index": pivot.index,
            "values": pivot.values,
            "aggregate_function": pivot.aggregate,
            "maintain_order": True,
        }
