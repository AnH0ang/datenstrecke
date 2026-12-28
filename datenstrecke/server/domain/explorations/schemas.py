from typing import Annotated, Any, Literal

import msgspec
from msgspec import Meta

from datenstrecke.server.domain.flows.schemas import Bar, Rows
from datenstrecke.server.lib.schema import Input, Output

FilterOp = Literal["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]


class Filter(msgspec.Struct):
    column: Annotated[str, Meta(min_length=1)]
    op: FilterOp
    value: Annotated[str, Meta(description="Read by the type of the column")] = ""


class RowsInput(Input):
    verbatim = frozenset({"sort"})

    filters: list[Filter] = []
    sort: Annotated[str, Meta(description="A column")] = ""
    descending: bool = False
    offset: Annotated[int, Meta(ge=0)] = 0
    rows: Rows = 1000


class QueryInput(Input):
    query: Annotated[str, Meta(min_length=1, description="One SELECT. A dataset is a table with its name")]
    rows: Rows = 1000


class ChartInput(Input):
    verbatim = frozenset({"x", "y", "color"})

    kind: Literal["bar", "line", "histogram", "scatter", "box"]
    x: Annotated[str, Meta(min_length=1, description="The column on the axis")]
    node: Annotated[str, Meta(description="A dataset")] = ""
    query: Annotated[str, Meta(description="One SELECT, in the place of a dataset")] = ""
    filters: list[Filter] = []
    y: Annotated[str, Meta(description="What is measured")] = ""
    measure: Literal["count", "sum", "mean", "median", "min", "max", "distinct"] = "count"
    color: Annotated[str, Meta(description="A column with a color for each value")] = ""
    every: Annotated[
        Literal["auto", "hour", "day", "week", "month", "quarter", "year"],
        Meta(description="For a time: how long each place on the axis is"),
    ] = "auto"
    bins: Annotated[int, Meta(ge=2, le=200, description="For numbers: about how many")] = 20
    limit: Annotated[int, Meta(ge=1, le=100, description="For text: how many values")] = 20

    def __post_init__(self) -> None:
        super().__post_init__()
        if bool(self.node) == bool(self.query):
            raise ValueError("Give either node or query")


class ChartPoint(Output):
    x: Any
    y: Annotated[float | None, Meta(description="For a box plot: the median")]
    series: str
    low: float | None
    q25: float | None
    q75: float | None
    high: float | None


class Chart(Output):
    """The numbers behind a chart."""

    axis: Literal["category", "number", "time"]
    places: Annotated[list[Any], Meta(description="Every place on the axis in order, also one without a point")]
    step: Annotated[float | None, Meta(description="How wide a place is, for numbers in bins")]
    every: Annotated[str, Meta(description="How long a place is, for a time")]
    series: list[str]
    points: list[ChartPoint]
    rows: Annotated[int, Meta(description="Rows that the chart is made of")]
    drawn: Annotated[int | None, Meta(description="For a scatter chart: how many of them it shows")]
    left_out: Annotated[int, Meta(description="Values of a text that did not fit on the axis")]


class Column(Output):
    """A column of a dataset, with its statistics."""

    name: str
    type: str
    nulls: int
    distinct: int | None = None
    min: Any = None
    max: Any = None
    mean: float | None = None
    std: float | None = None
    zeros: int | None = None
    q05: float | None = None
    q25: float | None = None
    median: float | None = None
    q75: float | None = None
    q95: float | None = None
    outliers: Annotated[int | None, Meta(description="Beyond 1.5 times the middle half")] = None
    histogram: list[Bar] = []


class DatasetProfile(Output):
    rows: int
    columns: list[Column]


class Relation(Output):
    a: str
    b: str
    measure: Literal["pearson", "correlation_ratio", "cramers_v"]
    value: Annotated[float | None, Meta(description="0 is not at all, 1 or -1 completely. null if it cannot be told")]


class RelationList(Output):
    """How strongly columns go together."""

    columns: list[str]
    skipped: Annotated[list[str], Meta(description="Nested columns, and text with too many values")]
    relations: list[Relation]
    rows: Annotated[int, Meta(description="Rows that were compared, taken evenly from all of them")]
    total: int
