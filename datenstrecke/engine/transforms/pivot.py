from typing import Literal

from datenstrecke.engine.ops.pivot import Pivoting
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class PivotTransform(Pivoting, BaseSingleTransform):
    """Turns the values of a column into columns."""

    type: Literal["pivot"] = "pivot"
