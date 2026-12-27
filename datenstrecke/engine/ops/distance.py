from typing import Annotated, Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn
from datenstrecke.engine.ops.kit import Kit

Place = Annotated[list[float | Column], Field(min_length=2, max_length=2)]
"""The columns of latitude and longitude, or two numbers for a fixed place."""


class Way(BaseSpec):
    from_: Place = Field(alias="from", description="Latitude and longitude: two columns, or two numbers")
    to: Place = Field(description="Latitude and longitude of the other place")
    unit: Literal["km", "m", "mi"] = "km"
    into: NewColumn = Field(default="distance", description="The column that gets the distance")


class Distance(BaseBuiltOp):
    distance: Way = Field(description="Measures the distance of two places in a straight line")

    def build(self, kit: Kit) -> Any:
        spec = self.distance
        ends = [kit.pl.col(end) if isinstance(end, str) else end for end in (*spec.from_, *spec.to)]
        return kit.lf.with_columns(kit.ds.distance(*ends, unit=spec.unit).alias(spec.into))
