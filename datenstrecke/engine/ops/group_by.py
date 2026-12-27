from typing import Annotated, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp, expressions_show


class Grouping(BaseSpec):
    by: list[str] = Field(description="Columns that form a group")
    agg: Annotated[dict[str, str], Field(min_length=1, description="Name to aggregate expression")]


class GroupBy(BaseOp):
    group_by: Grouping = Field(description="One row per group")

    @override
    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        keys = [f'"{column}"' for column in self.group_by.by]
        aggregates = [f'{context.render(sql)} AS "{name}"' for name, sql in self.group_by.agg.items()]
        grouped = f" GROUP BY {', '.join(keys)}" if keys else ""
        return frame.sql(f"SELECT {', '.join(keys + aggregates)} FROM self{grouped}")

    @override
    def export(self, context: Context) -> str:
        aggregates = {name: context.render(sql) for name, sql in self.group_by.agg.items()}
        return f"group_by({self.group_by.by!r}).agg({expressions_show(aggregates)})"

    @override
    def expressions(self) -> dict[str, str]:
        return {f"agg.{name}": sql for name, sql in self.group_by.agg.items()}
