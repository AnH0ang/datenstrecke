from typing import Literal

from datenstrecke.ops.transpose import Turning
from datenstrecke.transforms.base_single import BaseSingleTransform


class TransposeTransform(Turning, BaseSingleTransform):
    """Swaps rows and columns."""

    type: Literal["transpose"] = "transpose"
