from typing import Annotated, Any, override

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp
from datenstrecke.engine.ops.fields import Order
from datenstrecke.engine.ops.order import order_read


class Sort(BaseOp):
    sort: Annotated[Order, Field(min_length=1, description="Terms such as `spend DESC NULLS LAST`")]

    @override
    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        columns, options = order_read(self.sort)
        return [columns], options
