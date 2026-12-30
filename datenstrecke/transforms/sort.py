from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.ops.fields import Order
from datenstrecke.transforms.base_single import BaseSingleTransform


class SortTransform(BaseSingleTransform):
    """Orders the rows."""

    blamed: ClassVar[str] = "order"

    type: Literal["sort"] = "sort"
    order: Order = Field(min_length=1, description="Terms such as `spend DESC NULLS LAST`")

    def settings(self) -> Any:
        return self.order
