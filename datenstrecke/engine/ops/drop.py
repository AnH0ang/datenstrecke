from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp, Columns


class Drop(BaseOp):
    drop: Columns = Field(description="Columns to remove")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.drop], {}
