from typing import Any

from pydantic import Field, NonNegativeInt

from datenstrecke.ops.base import BaseOp


class Limit(BaseOp):
    limit: NonNegativeInt = Field(description="Number of rows to keep from the top")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.limit], {}
