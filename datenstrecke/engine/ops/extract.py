from typing import Annotated, Any, Self

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field, model_validator

from datenstrecke.engine.errors import message_of
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn, Pattern
from datenstrecke.engine.ops.kit import Kit


class Extracting(BaseSpec):
    column: Column
    pattern: Pattern = Field(description="A regular expression. What its brackets find goes into the new columns")
    into: Annotated[list[NewColumn], Field(min_length=1, description="A new column for each pair of brackets")]

    @model_validator(mode="after")
    def one_name_per_group(self) -> Self:
        try:
            groups = len(pl.Series([""]).str.extract_groups(self.pattern).struct.fields)
        except PolarsError as error:
            raise ValueError(f"The pattern is not a regular expression: {message_of(error)}") from error
        if groups != len(self.into):
            raise ValueError(f"The pattern has {groups} pairs of brackets, and there are {len(self.into)} new columns")
        return self


class Extract(BaseBuiltOp):
    extract: Extracting = Field(description="Takes the part of a text that fits a pattern")

    def build(self, kit: Kit) -> Any:
        spec = self.extract
        text = kit.pl.col(spec.column).str
        return kit.lf.with_columns(
            [text.extract(spec.pattern, index).alias(name) for index, name in enumerate(spec.into, 1)]
        )
