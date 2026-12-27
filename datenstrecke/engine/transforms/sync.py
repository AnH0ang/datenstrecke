from typing import Literal

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.transforms.base import BaseLazyTransform
from datenstrecke.engine.transforms.ports import DATA


class Sync(BaseLazyTransform):
    """Copies a table unchanged, to give it another place."""

    type: Literal["sync"] = "sync"

    def compile(self, inputs: Frames, context: Context) -> Frames:
        return {DATA: inputs[DATA]}
