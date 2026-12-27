from itertools import pairwise
from typing import Annotated, Any, Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn
from datenstrecke.engine.ops.kit import Kit


class Bins(BaseSpec):
    column: Column
    edges: list[float] | None = Field(default=None, description="Where one bin ends and the next one starts")
    equal: Annotated[int, Field(ge=2)] | None = Field(
        default=None, description="A number of bins that are equally wide"
    )
    quantiles: Annotated[int, Field(ge=2)] | None = Field(
        default=None, description="A number of bins that hold equally many rows, such as 4 for quartiles"
    )
    labels: list[str] | None = Field(default=None, description="A name for each bin, from the lowest one on")
    into: NewColumn = Field(description="The column that gets the name of the bin")

    @model_validator(mode="after")
    def fits(self) -> Self:
        if sum(value is not None for value in (self.edges, self.equal, self.quantiles)) != 1:
            raise ValueError("Give one of edges, equal or quantiles")
        if self.edges is not None and (not self.edges or sorted(set(self.edges)) != self.edges):
            raise ValueError("Give the edges in ascending order")
        if self.labels is not None and len(self.labels) != self.count:
            raise ValueError(f"There are {self.count} bins and {len(self.labels)} labels")
        return self

    @property
    def count(self) -> int:
        return len(self.edges) + 1 if self.edges else self.equal or self.quantiles or 0

    @property
    def names(self) -> list[str]:
        """The labels, or else what the edges say. Bins without edges are numbered from 1."""
        if self.labels or not self.edges:
            return self.labels or [str(number + 1) for number in range(self.count)]
        between = [f"{low:g} to {high:g}" for low, high in pairwise(self.edges)]
        return [f"under {self.edges[0]:g}", *between, f"{self.edges[-1]:g} and over"]


class Bin(BaseBuiltOp):
    bin: Bins = Field(description="Sorts numbers into a few ranges")

    def build(self, kit: Kit) -> Any:
        spec, column = self.bin, kit.pl.col(self.bin.column)
        if spec.quantiles:
            found = column.bin_quantiles(spec.quantiles, labels=spec.names)
        else:
            found = column.bin_intervals(spec.edges or spec.equal, labels=spec.names)
        return kit.lf.with_columns(found.cast(kit.pl.String).alias(spec.into))
