from typing import Literal

from datenstrecke.ops.group_by import Grouping
from datenstrecke.transforms.base_single import BaseSingleTransform


class GroupByTransform(Grouping, BaseSingleTransform):
    """Gives one row per group."""

    type: Literal["group_by"] = "group_by"
