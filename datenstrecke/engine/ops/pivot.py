from typing import Annotated, Any, Literal, override

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, Columns
from datenstrecke.engine.ops.kit import Kit

Aggregate = Literal["first", "last", "min", "max", "sum", "mean", "median", "len"]


class Pivoting(BaseSpec):
    on: str = Field(description="The column whose values become columns")
    on_columns: list[str | int | bool] = Field(
        default=[],
        description="The values to turn into columns. Empty finds them in the data, so the columns are known after a "
        "build",
    )
    index: Columns
    values: Column | Columns = Field(description="What fills the new columns")
    aggregate: Aggregate | Annotated[list[Aggregate], Field(min_length=1)] = Field(
        default="first", description="What becomes of several values. A list gives a set of columns for each"
    )


class Pivot(BaseBuiltOp):
    pivot: Pivoting = Field(description="Turns the values of a column into columns")

    @override
    def settled(self) -> bool:
        return bool(self.pivot.on_columns)

    def build(self, kit: Kit) -> Any:
        spec, pl = self.pivot, kit.pl
        wanted = spec.on_columns or kit.ds.distinct(kit.lf, spec.on)
        options = {"on_columns": wanted, "index": spec.index, "values": spec.values}

        def table(aggregate: str) -> Any:
            return kit.lf.pivot(spec.on, **options, aggregate_function=aggregate, maintain_order=True)

        if isinstance(spec.aggregate, str):
            return table(spec.aggregate)
        first, *others = [
            table(name).select(pl.col(spec.index), pl.exclude(spec.index).name.suffix(f"_{name}"))
            for name in spec.aggregate
        ]
        for other in others:
            first = first.join(other, on=spec.index, how="left", nulls_equal=True, maintain_order="left")
        return first
