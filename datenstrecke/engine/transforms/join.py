from typing import Any, ClassVar, Literal, override

from datenstrecke.engine.ops.join import JoinKeys
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, OTHER, Port


class JoinTransform(JoinKeys, BaseSingleTransform):
    """Adds the columns of another table. Rows without a match can go to outputs of their own."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}
    spare: ClassVar[tuple[str, ...]] = ("unmatched", "unmatched_other")

    type: Literal["join"] = "join"

    @override
    def ports(self) -> dict[str, Any]:
        named = {"unmatched": "unmatched", "unmatched_with": "unmatched_other"}
        return {"with": OTHER, **{field: port for field, port in named.items() if port in self.outputs}}
