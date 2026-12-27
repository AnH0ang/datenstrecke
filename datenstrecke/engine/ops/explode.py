from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp
from datenstrecke.engine.ops.fields import Columns


class Explode(BaseOp):
    explode: Columns = Field(description="List columns to turn into rows")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.explode], {}
