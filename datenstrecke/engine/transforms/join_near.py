from typing import Any, ClassVar, Literal, override

from datenstrecke.engine.ops.join_near import NearKeys
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, OTHER, Port


class JoinNearTransform(NearKeys, BaseSingleTransform):
    """Joins places that are close to each other."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}

    type: Literal["join_near"] = "join_near"

    @override
    def ports(self) -> dict[str, Any]:
        return {"with": OTHER}
