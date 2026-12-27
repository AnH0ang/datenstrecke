from typing import Any, ClassVar, Literal, override

from datenstrecke.engine.ops.join_asof import AsofKeys
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, OTHER, Port


class JoinAsofTransform(AsofKeys, BaseSingleTransform):
    """Joins the nearest earlier or later row of another table."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}

    type: Literal["join_asof"] = "join_asof"

    @override
    def ports(self) -> dict[str, Any]:
        return {"with": OTHER}
