from typing import Any, ClassVar, Literal, override

from datenstrecke.engine.ops.join_area import AreaKeys
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, OTHER, Port


class JoinAreaTransform(AreaKeys, BaseSingleTransform):
    """Joins each place to the areas that it lies in."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}

    type: Literal["join_area"] = "join_area"

    @override
    def ports(self) -> dict[str, Any]:
        return {"with": OTHER}
