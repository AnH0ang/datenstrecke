from typing import Any, ClassVar, Literal, override

from datenstrecke.engine.ops.concat import Appending
from datenstrecke.engine.transforms.base_single import BaseSingleTransform
from datenstrecke.engine.transforms.ports import DATA, Port


class ConcatTransform(Appending, BaseSingleTransform):
    """Appends the rows of all other inputs, in their order."""

    more: ClassVar[Port | None] = Port(required=False)

    type: Literal["concat"] = "concat"

    @override
    def problems(self) -> list[tuple[str, str]]:
        others = self.ports()["with"]
        return [] if others else [("inputs", "Name another input, whose rows are appended to the ones of data")]

    @override
    def ports(self) -> dict[str, Any]:
        return {"with": [port for port in self.inputs if port != DATA]}
