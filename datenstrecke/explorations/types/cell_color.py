from typing import Annotated, Literal

import polars as pl
from pydantic import BeforeValidator, Field

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.condition import Condition
from datenstrecke.explorations.types.drawing import numbers_only


class CellColor(BaseSpec):
    """Colors the cells of a column: all of them by how high their number is, or the ones that fit a rule."""

    column: str = Field(description="The column whose cells have a color")
    op: Literal["lt", "le", "gt", "ge", "eq", "ne"] | None = Field(
        default=None, description="How a rule compares. Without it, the color goes from pale to strong"
    )
    value: Annotated[str, BeforeValidator(str, json_schema_input_type=str | float | bool)] = Field(
        default="", description="What a rule compares the cells with"
    )
    color: Literal["blue", "green", "yellow", "red"] = Field(default="blue", description="Which color")

    def check(self, frame: pl.LazyFrame) -> None:
        """Refuse a column that is not there, and one that the rule or the scale does not fit."""
        schema = frame.collect_schema()
        if self.column not in schema:
            raise DefinitionError(column_missing(self.column, schema), field="colors")
        if self.op is None:
            numbers_only(schema, self.column, "A color without a rule", field="colors")
            return
        try:
            Condition(column=self.column, op=self.op, value=self.value).apply(frame)
        except DefinitionError as error:
            raise DefinitionError(error.message, field="colors") from error
