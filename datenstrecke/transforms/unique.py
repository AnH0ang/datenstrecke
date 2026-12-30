from typing import Literal

from datenstrecke.ops.unique import UniqueBy
from datenstrecke.transforms.base_single import BaseSingleTransform


class UniqueTransform(UniqueBy, BaseSingleTransform):
    """Keeps one row per key."""

    type: Literal["unique"] = "unique"
