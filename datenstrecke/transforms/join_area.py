from typing import Any, ClassVar, Literal

from datenstrecke.ops.join_area import AreaKeys
from datenstrecke.transforms.base_single import BaseSingleTransform
from datenstrecke.transforms.ports import DATA, OTHER, Port


class JoinAreaTransform(AreaKeys, BaseSingleTransform):
    """Joins each place to the areas that it lies in."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}

    type: Literal["join_area"] = "join_area"

    def ports(self) -> dict[str, Any]:
        return {"with": OTHER}
