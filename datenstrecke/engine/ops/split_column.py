from typing import Annotated, Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn
from datenstrecke.engine.ops.kit import Kit


class Splitting(BaseSpec):
    column: Column
    by: str = Field(min_length=1, description="The text between two parts, such as a comma")
    into: Annotated[list[NewColumn], Field(min_length=2, description="A new column for each part")]


class SplitColumn(BaseBuiltOp):
    split_column: Splitting = Field(description="Divides a text into columns. The last one gets all that is left")

    def build(self, kit: Kit) -> Any:
        spec = self.split_column
        parts = kit.pl.col(spec.column).str.splitn(spec.by, len(spec.into))
        return kit.lf.with_columns(
            [parts.struct.field(f"field_{index}").alias(name) for index, name in enumerate(spec.into)]
        )
