from typing import Literal

from datenstrecke.engine.ops.resample import Resampling
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class ResampleTransform(Resampling, BaseSingleTransform):
    """Gives one row for each hour, day or month, without gaps."""

    type: Literal["resample"] = "resample"
