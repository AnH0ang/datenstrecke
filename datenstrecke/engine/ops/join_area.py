from typing import Any, Literal, override

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import InputPort, OtherColumn
from datenstrecke.engine.ops.join_near import Coordinates
from datenstrecke.engine.ops.kit import Kit


class AreaKeys(BaseSpec):
    at: Coordinates = Field(description="The columns of latitude and longitude here")
    area: OtherColumn = Field(description="The column there that holds polygons, as GeoJSON or WKT")
    how: Literal["left", "inner"] = Field(default="left", description="left also keeps rows without a match")
    suffix: str = "_right"


class AreaWith(AreaKeys):
    with_: InputPort = Field(alias="with", description="The input with the areas, by its port")


class JoinArea(BaseBuiltOp):
    join_area: AreaWith = Field(description="Joins each place to the areas that it lies in")

    @override
    def ports(self) -> list[str]:
        return [self.join_area.with_]

    def build(self, kit: Kit) -> Any:
        spec = self.join_area
        options = {name: value for name, value in spec if name != "with_"}
        return kit.lf.pipe(kit.ds.join_area, kit.inputs[spec.with_], **options)
