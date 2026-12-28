from typing import Any

from pydantic import Field

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Condition, OutputPort
from datenstrecke.engine.ops.kit import Kit


class Filtering(BaseSpec):
    where: Condition = Field(description="A condition for one row")
    rest: OutputPort = Field(description="An output of the transform, which gets the other rows")


class Filter(BaseBuiltOp):
    filter: Condition | Filtering = Field(description="Keeps the rows for which this is true")

    def where(self, context: Context) -> str:
        return context.render(self.filter.where if isinstance(self.filter, Filtering) else self.filter)

    def build(self, kit: Kit) -> Any:
        # Not `pl.sql_expr`, which knows no types and refuses to compare a day with a text.
        return kit.lf.sql(f"SELECT * FROM self WHERE {self.where(kit.context)}")

    def outputs(self) -> list[str]:
        return [self.filter.rest] if isinstance(self.filter, Filtering) else []

    def others(self, kit: Kit) -> dict[str, Any]:
        # Also the rows for which nobody can tell, because a value is missing.
        others = f"SELECT * FROM self WHERE ({self.where(kit.context)}) IS NOT TRUE"
        return {port: kit.lf.sql(others) for port in self.outputs()}
