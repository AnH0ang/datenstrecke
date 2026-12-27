from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp


class DropNulls(BaseOp):
    drop_nulls: list[str] = Field(description="Columns to test. Empty means all columns")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.drop_nulls or None], {}
