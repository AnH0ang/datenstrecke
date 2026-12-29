from typing import Literal

from datenstrecke.ops.unpivot import Unpivoting
from datenstrecke.transforms.base_single import BaseSingleTransform


class UnpivotTransform(Unpivoting, BaseSingleTransform):
    """Turns columns into rows."""

    type: Literal["unpivot"] = "unpivot"
