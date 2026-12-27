from typing import Literal

from datenstrecke.engine.ops.transpose import Turning
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class TransposeTransform(Turning, BaseSingleTransform):
    """Swaps rows and columns."""

    type: Literal["transpose"] = "transpose"
