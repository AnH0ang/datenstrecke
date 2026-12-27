from typing import Literal

from datenstrecke.engine.ops.top import Best
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class TopTransform(Best, BaseSingleTransform):
    """Keeps the first rows of each group."""

    type: Literal["top"] = "top"
