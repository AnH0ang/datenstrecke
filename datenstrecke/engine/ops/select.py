from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp, Columns


class Select(BaseOp):
    select: Columns = Field(description="Columns to keep, in order")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.select], {}
