from typing import Literal

from datenstrecke.engine.ops.unique import UniqueBy
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class UniqueTransform(UniqueBy, BaseSingleTransform):
    """Keeps one row per key."""

    type: Literal["unique"] = "unique"
