from typing import Literal

from datenstrecke.engine.ops.group_by import Grouping
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class GroupByTransform(Grouping, BaseSingleTransform):
    """Gives one row per group."""

    type: Literal["group_by"] = "group_by"
