from typing import Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.pick import Chosen


class Unpivoting(BaseSpec):
    on: Chosen = Field(description="Columns that become rows")
    index: list[str] = []
    variable_name: str = "variable"
    value_name: str = "value"


class Unpivot(BaseBuiltOp):
    unpivot: Unpivoting = Field(description="Turns columns into rows")

    def build(self, kit: Kit) -> Any:
        spec = self.unpivot
        names = {"variable_name": spec.variable_name, "value_name": spec.value_name}
        return kit.lf.unpivot(on=kit.names(spec.on), index=spec.index, **names)
