from typing import Any, ClassVar, Literal, override

from datenstrecke.engine.ops.join_fuzzy import FuzzyKeys
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, OTHER, Port


class JoinFuzzyTransform(FuzzyKeys, BaseSingleTransform):
    """Joins texts that are written alike, such as names with typing errors."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}

    type: Literal["join_fuzzy"] = "join_fuzzy"

    @override
    def ports(self) -> dict[str, Any]:
        return {"with": OTHER}
