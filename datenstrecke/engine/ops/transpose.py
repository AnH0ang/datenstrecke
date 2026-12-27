from typing import Any, override

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn
from datenstrecke.engine.ops.kit import Kit


class Turning(BaseSpec):
    names: Column = Field(description="The column whose values become the names of the new columns")
    columns: list[str] = Field(
        default=[], description="Those values. Empty finds them in the data, so the columns are known after a build"
    )
    into: NewColumn = Field(default="column", description="The column that gets the old names")


class Transpose(BaseBuiltOp):
    transpose: Turning = Field(description="Swaps rows and columns")

    @override
    def settled(self) -> bool:
        return bool(self.transpose.columns)

    def build(self, kit: Kit) -> Any:
        spec = self.transpose
        rows = kit.lf.unpivot(index=spec.names, variable_name=spec.into, value_name="__value")
        return rows.pivot(
            spec.names,
            on_columns=spec.columns or kit.ds.distinct(kit.lf, spec.names),
            index=spec.into,
            values="__value",
            aggregate_function="first",
            maintain_order=True,
        )
