from collections.abc import Iterator, Mapping
from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.steps.function import StepFunction
from datenstrecke.engine.transforms.base_ops import BaseOpsTransform
from datenstrecke.engine.transforms.ports import DATA, Port, Signature


class Query(BaseOpsTransform):
    """Transforms a table with an ordered list of ops.

    Joins read the other inputs by their port, and an op can write the rows it leaves out to an output of its own.
    """

    more: ClassVar[Port | None] = Port(required=False)

    type: Literal["query"] = "query"
    ops: list[BaseOp] = Field(description="The steps, applied in order to the input `data`")

    def steps(self) -> dict[str, BaseOp]:
        return {f"ops.{index}.{op.tag()}": op for index, op in enumerate(self.ops)}

    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        others = (port for _, port in self.outputs_named())
        return Signature(self.takes, dict.fromkeys([DATA, *others], "table"), self.more)

    def outputs_named(self) -> Iterator[tuple[str, str]]:
        """Field and output port, for every op that writes one of its own."""
        return ((place, port) for place, op in self.steps().items() for port in op.outputs())

    def problems(self) -> list[tuple[str, str]]:
        taken, found = {DATA}, []
        for place, port in self.outputs_named():
            if port in taken:
                found.append((place, f"The output {port} is already written. Choose another name"))
            taken.add(port)
        return found

    def mentions(self) -> list[tuple[str, str]]:
        return [(f"{place}.with", port) for place, op in self.steps().items() for port in op.ports()]
