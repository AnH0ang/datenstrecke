import math
from collections.abc import Iterator
from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec, unset
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.answer import ChartAnswer, RowAxis, finite, points_of, written
from datenstrecke.explorations.types.axis import Axis, Every, axis_of

POINTS = 2_000
"""Points that a scatter chart draws."""
CELLS = 10_000
"""Cells that a heat map can have."""
COLORS = 5
OTHER = "Other"

AXIS = {"bar", "line", "area", "histogram", "scatter", "box"}
"""The kinds with an axis for what is measured. A line and a scale can be set on it."""


class Reference(BaseSpec):
    """A line across a chart, such as a target."""

    value: float = Field(description="Where it stands on the axis of what is measured")
    label: str = Field(default="", description="What it says")


class Drawing(BaseSpec):
    """What a chart shows of a table, and how."""

    kind: Literal["bar", "line", "area", "histogram", "scatter", "box", "heatmap", "figure"] = Field(
        description="figure is one number, without an axis"
    )
    x: str = Field(default="", description="The column on the horizontal axis. Every kind but figure needs it")
    y: str = Field(default="", description="The column that is measured. Counting rows needs none")
    measure: Literal["count", "sum", "mean", "median", "min", "max", "distinct"] = Field(
        default="count", description="What is taken of the column"
    )
    color: str = Field(default="", description="A column with a color for each of its values")
    row: str = Field(default="", description="For a heatmap: the column on the vertical axis")
    every: Every = Field(default="auto", description="For a time: how long each place on the axis is")
    bins: int = Field(default=20, ge=2, le=200, description="For numbers: about how many places the axis has")
    limit: int = Field(default=20, ge=1, le=100, description="For text: how many values, the highest first")
    share: bool = Field(default=False, description="Shows each color as its share of the whole")
    log: bool = Field(default=False, description="Whether what is measured has a logarithmic axis")
    references: list[Reference] = Field(
        default=[], description="Lines across the chart, such as a target. A figure is compared with the first one"
    )
    trend: str = Field(
        default="",
        exclude_if=unset,
        description="For a figure: a column with times. It then shows the last period, and how it changed",
    )

    def problems(self) -> Iterator[tuple[str, str]]:
        """Fields that don't fit together, each with a message."""
        added = self.measure in ("count", "sum")
        stacked = self.kind in ("bar", "histogram") and self.color and added
        if self.kind != "figure" and not self.x:
            yield "x", "Choose the column on the axis"
        if self.kind == "scatter" and not self.y:
            yield "y", "Choose a column for each axis"
        elif self.kind == "box" and not self.y:
            yield "y", "Choose the column whose spread is shown"
        elif self.kind != "histogram" and self.measure != "count" and not self.y:
            yield "y", f"Choose the column to take the {self.measure} of"
        if self.kind == "heatmap" and not self.row:
            yield "row", "Choose the column on the vertical axis"
        if self.share and not (self.kind in ("bar", "area") and self.color and added):
            yield "share", "Shares need bars or areas with a color, and a number of rows or a sum"
        if self.log and (self.kind not in AXIS - {"area"} or stacked):
            yield "log", "A logarithmic axis can't show areas, or bars that stand on each other"
        if self.references and (self.kind == "heatmap" or self.share):
            yield "references", "Only a chart with an axis for its values can have a line across it"
        if self.trend and self.kind != "figure":
            yield "trend", "Only a key figure has a trend"

    def draw(self, frame: pl.LazyFrame) -> ChartAnswer:
        for field, message in self.problems():
            raise DefinitionError(message, field=field)
        schema = frame.collect_schema()
        for field in ("x", "y", "color", "row", "trend"):
            name = getattr(self, field)
            if name and name not in schema:
                raise DefinitionError(column_missing(name, schema), field=field)
        for name in filter(None, (self.x, self.row)):
            # Only text has a place for what is missing.
            if schema[name].is_numeric() or schema[name].is_temporal():
                frame = frame.drop_nulls(name)
        match self.kind:
            case "scatter":
                return self.scatter(frame, schema)
            case "box":
                return self.boxes(frame, schema)
            case "heatmap":
                return self.cells(frame, schema)
            case "figure":
                return self.figure(frame, schema)
            case _:
                return self.measured(frame, schema)

    def measured(self, frame: pl.LazyFrame, schema: pl.Schema) -> ChartAnswer:
        """One value per place, and per color."""
        value = self.value(schema)
        axis = axis_of(frame, self.x, bins=self.bins, every=self.every, spaced=self.kind != "bar")
        color, series = self.colors(frame)
        data = frame.select(x=axis.place, value=pl.col(self.y or self.x), series=color)
        data, places, left_out = self.ranked(data, "x", axis, value)
        found = data.group_by("x", "series").agg(finite(value).alias("y")).collect()
        return self.answer(axis, places, found, series, frame, left_out=left_out)

    def cells(self, frame: pl.LazyFrame, schema: pl.Schema) -> ChartAnswer:
        """One value for each pair of places."""
        value = self.value(schema)
        across = axis_of(frame, self.x, bins=self.bins, every=self.every, spaced=True)
        down = axis_of(frame, self.row, bins=self.bins, every=self.every, spaced=True)
        data = frame.select(x=across.place, row=down.place, value=pl.col(self.y or self.x))
        data, places, left_out = self.ranked(data, "x", across, value)
        data, rows, rows_left_out = self.ranked(data, "row", down, value)
        # The values choose which categories are shown. Their names order them, as in a calendar.
        places, rows = sorted(places), sorted(rows)
        if len(places) * len(rows) > CELLS:
            raise DefinitionError(f"This heat map has more than {CELLS:,} cells. Choose longer times or fewer bins")
        found = data.group_by("x", "row").agg(finite(value).alias("y")).collect()
        answer = self.answer(across, places, found, [""], frame, left_out=left_out)
        written_rows = [written(place) for place in rows]
        answer.row_axis = RowAxis(
            axis=down.kind, places=written_rows, step=down.step, every=down.every, left_out=rows_left_out
        )
        return answer

    def ranked(self, data: pl.LazyFrame, name: str, axis: Axis, value: pl.Expr) -> tuple[pl.LazyFrame, list[Any], int]:
        """The places of an axis and the rows that lie on them. Of categories, the ones with the highest values."""
        if axis.places is not None:
            return data, axis.places, 0
        found = data.group_by(name).agg(value.alias("y")).sort("y", name, descending=[True, False]).collect()[name]
        places = found.head(self.limit).to_list()
        return data.filter(pl.col(name).is_in(places)), places, max(len(found) - self.limit, 0)

    def figure(self, frame: pl.LazyFrame, schema: pl.Schema) -> ChartAnswer:
        """One number for all rows, or one for each period of its trend."""
        value = finite(self.value(schema)).alias("y")
        if not self.trend:
            found = frame.select(value=pl.col(self.y or schema.names()[0])).select(value).collect()
            return self.answer(Axis("category", pl.lit("")), [], found, [""], frame, left_out=0)
        dtype = schema[self.trend]
        if not (dtype == pl.Date or isinstance(dtype, pl.Datetime)):
            raise DefinitionError(f"A trend needs dates, and {self.trend} is of the type {dtype}", field="trend")
        frame = frame.drop_nulls(self.trend)
        axis = axis_of(frame, self.trend, bins=self.bins, every=self.every, spaced=True)
        found = frame.select(x=axis.place, value=pl.col(self.y or self.trend)).group_by("x").agg(value).collect()
        return self.answer(axis, axis.places or [], found, [""], frame, left_out=0)

    def value(self, schema: pl.Schema) -> pl.Expr:
        """What is measured, from the column `value`."""
        if self.kind == "histogram" or self.measure == "count":
            return pl.len()
        if self.measure == "distinct":
            return pl.col("value").n_unique()
        numbers_only(schema, self.y, f"The {self.measure}", field="y")
        return getattr(pl.col("value").cast(pl.Float64).fill_nan(None), self.measure)()

    def colors(self, frame: pl.LazyFrame) -> tuple[pl.Expr, list[str]]:
        """The series of a row, and all of them. The most frequent have a color each, and the others share one."""
        if not self.color:
            return pl.lit(""), [""]
        value = pl.col(self.color).cast(pl.String).fill_null("null")
        ranked = frame.group_by(value.alias("name")).len("n").sort("n", "name", descending=[True, False])
        names = ranked.limit(COLORS + 1).collect()["name"].to_list()
        if len(names) <= COLORS:
            return value, sorted(names)
        kept = sorted(names[: COLORS - 1])
        return pl.when(value.is_in(kept)).then(value).otherwise(pl.lit(OTHER)), [*kept, OTHER]

    def boxes(self, frame: pl.LazyFrame, schema: pl.Schema) -> ChartAnswer:
        """The middle half of the values at each place, and how far the others reach without the outliers."""
        numbers_only(schema, self.y, "A box plot", field="y")
        frame = frame.drop_nulls(self.y)
        axis = axis_of(frame, self.x, bins=self.bins, every=self.every, spaced=False)
        y = pl.col("value")
        q25, q75 = y.quantile(0.25, "linear"), y.quantile(0.75, "linear")
        reach = 1.5 * (q75 - q25)
        found = (
            frame.select(axis.place.alias("x"), value=pl.col(self.y).cast(pl.Float64))
            .filter(y.is_finite())
            .group_by("x")
            .agg(
                pl.len().alias("n"),
                y.median().alias("y"),
                y.filter(y >= q25 - reach).min().alias("low"),
                q25.alias("q25"),
                q75.alias("q75"),
                y.filter(y <= q75 + reach).max().alias("high"),
            )
            .sort("n", "x", descending=[True, False])
            .collect()
        )
        places, left_out = axis.places, 0
        if places is None:
            left_out = max(found.height - self.limit, 0)
            found = found.head(self.limit)
            places = found["x"].to_list()
        return self.answer(axis, places, found.drop("n"), [""], frame, left_out=left_out)

    def scatter(self, frame: pl.LazyFrame, schema: pl.Schema) -> ChartAnswer:
        """Single rows. Of many, every tenth or hundredth is drawn."""
        dtype = schema[self.x]
        timed = dtype == pl.Date or isinstance(dtype, pl.Datetime)
        if not timed:
            numbers_only(schema, self.x, "A scatter chart", field="x")
        numbers_only(schema, self.y, "A scatter chart", field="y")
        color, series = self.colors(frame.drop_nulls([self.x, self.y]))
        x = pl.col(self.x) if timed else finite(pl.col(self.x))
        wanted = frame.select(x=x, y=finite(pl.col(self.y)), series=color).drop_nulls(["x", "y"])
        rows = wanted.select(pl.len()).collect().item()
        found = wanted.gather_every(max(math.ceil(rows / POINTS), 1)).collect()
        return ChartAnswer(
            axis="time" if timed else "number",
            places=[],
            series=series,
            points=points_of(found),
            rows=rows,
            drawn=found.height,
        )

    def answer(
        self, axis: Axis, places: list[Any], found: pl.DataFrame, series: list[str], frame: pl.LazyFrame, left_out: int
    ) -> ChartAnswer:
        return ChartAnswer(
            axis=axis.kind,
            places=[written(place) for place in places],
            step=axis.step,
            every=axis.every,
            series=series,
            points=points_of(found),
            rows=frame.select(pl.len()).collect().item(),
            left_out=left_out,
        )


def numbers_only(schema: pl.Schema, column: str, use: str, field: str = "") -> None:
    """Refuse a column that is not made of numbers. True and false count as 1 and 0."""
    dtype = schema[column]
    if not (dtype.is_numeric() or dtype == pl.Boolean):
        raise DefinitionError(f"{use} needs numbers, and {column} is of the type {dtype}", field=field)
