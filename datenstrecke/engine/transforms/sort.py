from typing import Any, ClassVar, Literal, override

from pydantic import Field

from datenstrecke.engine.ops.fields import Order
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class SortTransform(BaseSingleTransform):
    """Orders the rows."""

    blamed: ClassVar[str] = "order"

    type: Literal["sort"] = "sort"
    order: Order = Field(min_length=1, description="Terms such as `spend DESC NULLS LAST`")

    @override
    def settings(self) -> Any:
        return self.order
