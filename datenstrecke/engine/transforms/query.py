from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops import Op
from datenstrecke.engine.transforms.base import DATA, LazyTransform, Port


class Query(LazyTransform):
    """Transforms a dataset with an ordered list of ops. Joins read the other inputs by their port."""

    more: ClassVar[Port | None] = Port(required=False)

    type: Literal["query"] = "query"
    ops: list[Op] = Field(description="The steps, applied in order to the input `data`")

    def mentions(self) -> list[tuple[str, str]]:
        return [(f"ops.{index}.{op.tag()}.with", port) for index, op in enumerate(self.ops) for port in op.references()]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame = inputs[DATA]
        for op in self.ops:
            frame = op.apply(frame, inputs, context)
        return {DATA: frame}
