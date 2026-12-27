from typing import Annotated, override

from pydantic import Field

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base_computed import BaseComputedOp
from datenstrecke.engine.ops.fields import Computed, Condition, Given, NewColumn, given_sql


class Branch(BaseSpec):
    if_: Condition = Field(alias="if", description="A condition for one row")
    then: Given = Field(description="The value of the rows for which it is the first true one")


class Cases(BaseSpec):
    into: NewColumn = Field(description="The column that gets the value")
    when: Annotated[list[Branch], Field(min_length=1, description="Conditions with their values, tried in order")]
    otherwise: Given = Field(default=None, description="The value of all other rows")


class Case(BaseComputedOp):
    case: Cases = Field(description="Gives each row the value of the first condition that is true")

    def computed(self, context: Context) -> dict[str, str]:
        branches = [f"WHEN {context.render(item.if_)} THEN {given_sql(item.then, context)}" for item in self.case.when]
        return {self.case.into: f"CASE {' '.join(branches)} ELSE {given_sql(self.case.otherwise, context)} END"}

    @override
    def expressions(self) -> dict[str, str]:
        found = {f"when.{index}.if": item.if_ for index, item in enumerate(self.case.when)}
        values = {f"when.{index}.then": item.then for index, item in enumerate(self.case.when)}
        values["otherwise"] = self.case.otherwise
        return found | {f"{place}.expr": value.expr for place, value in values.items() if isinstance(value, Computed)}
