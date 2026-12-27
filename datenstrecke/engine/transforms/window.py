from typing import Literal

from datenstrecke.engine.ops.window import Windowing
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class WindowTransform(Windowing, BaseSingleTransform):
    """Computes from other rows of the group, and keeps every row."""

    type: Literal["window"] = "window"
