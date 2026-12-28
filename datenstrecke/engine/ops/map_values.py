from typing import Annotated, Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, Given, NewColumn, given_sql
from datenstrecke.engine.ops.kit import Kit


class Mapping(BaseSpec):
    column: Column
    to: Annotated[dict[str, bool | int | float | str | None], Field(min_length=1, description="Old value to new value")]
    otherwise: Given = Field(default=None, description="The new value of all others. Without it they stay")
    into: NewColumn | None = Field(default=None, exclude_if=unset, description="A new column in the place of the old")


class MapValues(BaseBuiltOp):
    map_values: Mapping = Field(description="Replaces the values of a column by a list of new ones")

    def build(self, kit: Kit) -> Any:
        spec, column = self.map_values, kit.pl.col(self.map_values.column)

        def new(others: Any) -> Any:
            values = column.cast(kit.pl.String).replace_strict(list(spec.to), list(spec.to.values()), default=others)
            return values.alias(spec.into or spec.column)

        if spec.otherwise is None:
            return kit.lf.with_columns(new(column))
        others = {"__others": given_sql(spec.otherwise, kit.context)}
        return kit.lf.pipe(kit.ds.with_sql, others).with_columns(new(kit.pl.col("__others"))).drop("__others")
