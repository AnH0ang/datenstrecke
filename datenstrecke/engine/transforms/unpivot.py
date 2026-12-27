from typing import Literal

from datenstrecke.engine.ops.unpivot import Unpivoting
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class UnpivotTransform(Unpivoting, BaseSingleTransform):
    """Turns columns into rows."""

    type: Literal["unpivot"] = "unpivot"
