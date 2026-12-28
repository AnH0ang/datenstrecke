from typing import Any, ClassVar, Literal

from datenstrecke.engine.ops.compare_rows import Comparing
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, OTHER, Port


class CompareRowsTransform(Comparing, BaseSingleTransform):
    """Keeps the rows that another table has too, or the ones that it lacks."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), OTHER: Port()}

    type: Literal["compare_rows"] = "compare_rows"

    def ports(self) -> dict[str, Any]:
        return {"with": OTHER}
