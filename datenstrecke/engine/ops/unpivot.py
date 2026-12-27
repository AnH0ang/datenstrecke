from typing import Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp, Columns


class Unpivoting(BaseSpec):
    on: Columns = Field(description="Columns that become rows")
    index: list[str] = []
    variable_name: str = "variable"
    value_name: str = "value"


class Unpivot(BaseOp):
    unpivot: Unpivoting = Field(description="Turns columns into rows")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [], self.unpivot.model_dump()
