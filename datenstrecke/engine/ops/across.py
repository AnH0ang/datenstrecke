from typing import Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Expression
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.pick import Chosen
from datenstrecke.engine.sql import expression_check


class Many(BaseSpec):
    columns: Chosen = Field(description="The columns to compute it for")
    expression: Expression = Field(description="An expression in which {column} stands for the column")
    name: str = Field(default="{column}", description="The name of each result. {column} alone replaces the column")


class Across(BaseBuiltOp):
    across: Many = Field(description="Computes the same expression for many columns")

    def build(self, kit: Kit) -> Any:
        spec = self.across
        expression = expression_check(kit.context.render(spec.expression))
        return kit.lf.pipe(kit.ds.across, kit.each(spec.columns), expression, name=spec.name)
