from typing import Any

from pydantic import Field

from datenstrecke.core.family import BaseSpec
from datenstrecke.ops.base import BaseBuiltOp
from datenstrecke.ops.fields import Expression
from datenstrecke.ops.kit import Kit
from datenstrecke.ops.pick import Chosen


class Many(BaseSpec):
    columns: Chosen = Field(description="The columns to compute it for")
    expression: Expression = Field(description="An expression in which {column} stands for the column")
    name: str = Field(default="{column}", description="The name of each result. {column} alone replaces the column")


class Across(BaseBuiltOp):
    across: Many = Field(description="Computes the same expression for many columns")

    def build(self, kit: Kit) -> Any:
        spec = self.across
        expression = kit.context.render(spec.expression)
        return kit.lf.pipe(kit.ds.across, kit.each(spec.columns), expression, name=spec.name)
