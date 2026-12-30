from typing import Literal

from datenstrecke.ops.window import Windowing
from datenstrecke.transforms.base_single import BaseSingleTransform


class WindowTransform(Windowing, BaseSingleTransform):
    """Computes from other rows of the group, and keeps every row."""

    type: Literal["window"] = "window"
