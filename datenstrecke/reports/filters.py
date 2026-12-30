"""What readers can filter a report by."""

from collections.abc import Iterable, Iterator
from contextlib import suppress
from typing import Literal

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.reports.report import ReportFilter
from datenstrecke.runs.workspace import Workspace

VALUES = 200
"""How many values there are to choose from. Nobody reads a longer list."""


class FilterAnswer(BaseModel):
    column: str
    label: str
    kind: Literal["choice", "number", "time"] = "choice"
    values: list[str] = []
    more: bool = False
    """Whether the column has more values than are listed."""
    low: str = ""
    high: str = ""
    """The lowest and the highest number, or the first and the last day."""
    error: str = ""


def filter_read(workspace: Workspace, wanted: ReportFilter, explorations: Iterable[BaseExploration]) -> FilterAnswer:
    """The values of a column in the rows that the items show, and in no others."""
    answer = FilterAnswer(column=wanted.column, label=wanted.label or wanted.column)
    columns = [*columns_named(workspace, wanted.column, explorations)]
    if not columns:
        return answer.model_copy(update={"error": f"No item has a column {wanted.column}"})
    kind = kind_of(columns[0])
    # A column can have the same name in two tables and hold something else.
    fitting = [column for column in columns if kind_of(column) == kind]
    if kind == "choice":
        found = pl.concat(text_of(column) for column in fitting).unique().sort("value").limit(VALUES + 1).collect()
        values = found["value"].to_list()
        return answer.model_copy(update={"values": values[:VALUES], "more": len(values) > VALUES})
    spans = pl.concat(span_of(column) for column in fitting)
    low, high = spans.select(pl.col("low").min(), pl.col("high").max()).collect().row(0)
    ends = {"low": "" if low is None else str(low), "high": "" if high is None else str(high)}
    return answer.model_copy(update={"kind": kind, **ends})


def columns_named(workspace: Workspace, name: str, explorations: Iterable[BaseExploration]) -> Iterator[pl.LazyFrame]:
    """The column in each table that has it. Items that show the same rows count once."""
    sources = {asked.model_dump_json(include={"node", "query", "filters"}): asked for asked in explorations}
    for asked in sources.values():
        # The item itself says what is wrong with it.
        with suppress(DefinitionError, StepError, PolarsError, OSError):
            frame = asked.frame(workspace)
            if name in frame.collect_schema():
                yield frame.select(value=pl.col(name))


def kind_of(column: pl.LazyFrame) -> Literal["choice", "number", "time"]:
    dtype = column.collect_schema()["value"]
    if dtype == pl.Date or isinstance(dtype, pl.Datetime):
        return "time"
    return "number" if dtype.is_numeric() else "choice"


def text_of(column: pl.LazyFrame) -> pl.LazyFrame:
    return column.select(pl.col("value").cast(pl.String).fill_null("null"))


def span_of(column: pl.LazyFrame) -> pl.LazyFrame:
    value, dtype = pl.col("value"), column.collect_schema()["value"]
    if isinstance(dtype, pl.Datetime):
        value = (value.dt.convert_time_zone("UTC") if dtype.time_zone else value).dt.date()
    if dtype.is_numeric():
        value = value.cast(pl.Float64).fill_nan(None)
    return column.select(value.min().alias("low"), value.max().alias("high"))
