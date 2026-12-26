from typing import Literal

from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.nodes.base import LazyNode, Reference
from datenstrecke.engine.ops import Op


class Query(LazyNode):
    """Transforms data with an ordered list of ops."""

    type: Literal["query"] = "query"
    input: Reference = Field(description="The node to read")
    ops: list[Op] = Field(description="The steps, applied in order")

    def references(self) -> dict[str, str]:
        joined = [reference for op in self.ops for reference in op.references()]
        return {"self": self.input, **{reference: reference for reference in joined}}

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame = inputs["self"]
        for op in self.ops:
            frame = op.apply(frame, inputs, context)
        return {"": frame}
