from typing import Any, override

from pydantic import Field, NonNegativeInt

from datenstrecke.engine.ops.base import BaseOp


class Limit(BaseOp):
    limit: NonNegativeInt = Field(description="Number of rows to keep from the top")

    @override
    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.limit], {}
