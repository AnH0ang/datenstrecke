from typing import Annotated

import polars as pl
from pydantic import Field

from datenstrecke.engine.code import query_written
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp


class Grouping(BaseSpec):
    by: list[str] = Field(description="Columns that form a group")
    agg: Annotated[dict[str, str], Field(min_length=1, description="Name to aggregate expression")]


class GroupBy(BaseOp):
    group_by: Grouping = Field(description="One row per group")

    def statement(self, context: Context) -> list[str]:
        """The query, line by line."""
        keys = [f'"{column}"' for column in self.group_by.by]
        aggregates = [f'{context.render(sql)} AS "{name}"' for name, sql in self.group_by.agg.items()]
        *others, last = [f"    {column}," for column in keys + aggregates]
        grouped = [f"GROUP BY {', '.join(keys)}"] if keys else []
        return ["SELECT", *others, last.removesuffix(","), "FROM self", *grouped]

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.sql("\n".join(self.statement(context)))

    def export(self, context: Context) -> str:
        return f"sql({query_written(self.statement(context))})"

    def expressions(self) -> dict[str, str]:
        return {f"agg.{name}": sql for name, sql in self.group_by.agg.items()}
