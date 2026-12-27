from typing import Literal

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.transforms.base import DATA, LazyTransform


class Sync(LazyTransform):
    """Copies a dataset unchanged, to give it another place."""

    type: Literal["sync"] = "sync"

    def compile(self, inputs: Frames, context: Context) -> Frames:
        return {DATA: inputs[DATA]}
