from typing import Literal

from datenstrecke.ops.top import Best
from datenstrecke.transforms.base_single import BaseSingleTransform


class TopTransform(Best, BaseSingleTransform):
    """Keeps the first rows of each group."""

    type: Literal["top"] = "top"
