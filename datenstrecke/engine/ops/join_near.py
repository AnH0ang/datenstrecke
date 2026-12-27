from typing import Annotated, Any, Literal, override

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, InputPort, NewColumn, OtherColumn
from datenstrecke.engine.ops.kit import Kit

Coordinates = Annotated[list[Column], Field(min_length=2, max_length=2)]


class NearKeys(BaseSpec):
    at: Coordinates = Field(description="The columns of latitude and longitude here")
    to: Annotated[list[OtherColumn], Field(min_length=2, max_length=2)] = Field(
        description="The columns of latitude and longitude there"
    )
    within: Annotated[float, Field(gt=0)] | None = Field(
        default=None, description="The largest distance. Without it, every pair of rows is compared"
    )
    unit: Literal["km", "m", "mi"] = "km"
    keep: Literal["nearest", "all"] = Field(default="nearest", description="Only the nearest place, or all of them")
    how: Literal["left", "inner"] = Field(default="left", description="left also keeps rows without a match")
    into: NewColumn = Field(default="distance", description="The column that gets the distance")
    suffix: str = "_right"


class NearWith(NearKeys):
    with_: InputPort = Field(alias="with", description="The input to join, by its port")


class JoinNear(BaseBuiltOp):
    join_near: NearWith = Field(description="Joins places that are close to each other")

    @override
    def ports(self) -> list[str]:
        return [self.join_near.with_]

    def build(self, kit: Kit) -> Any:
        spec = self.join_near
        options = {name: value for name, value in spec if name != "with_" and value is not None}
        return kit.lf.pipe(kit.ds.join_near, kit.inputs[spec.with_], **options)
