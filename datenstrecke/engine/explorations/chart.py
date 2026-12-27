import math
from datetime import date
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError, column_missing
from datenstrecke.engine.explorations.axis import Axis, Every, axis_of
from datenstrecke.engine.explorations.base import BaseExploration, Found, numbers_only
from datenstrecke.engine.workspace import Workspace

POINTS = 2_000
"""Points that a scatter chart draws."""
COLORS = 5
OTHER = "Other"


class Point(BaseModel):
    x: str | float | None = None
    y: float | None = None
    series: str = ""
    low: float | None = None
    q25: float | None = None
    q75: float | None = None
    high: float | None = None


class ChartAnswer(BaseModel):
    axis: Literal["category", "number", "time"]
    places: list[str | float]
    """Every place on the axis, in order. Empty for a scatter chart."""
    step: float | None = None
    """How wide a place is, where numbers were put into bins."""
    every: str = ""
    series: list[str] = []
    points: list[Point]
    rows: int
    """Rows that the chart is made of."""
    drawn: int | None = None
    """For a scatter chart: how many of them it shows."""
    left_out: int = 0
    """Categories that did not fit on the axis."""


class Chart(BaseExploration):
    """The numbers behind one chart."""

    type: Literal["chart"] = "chart"
    kind: Literal["bar", "line", "histogram", "scatter", "box"]
    x: str
    y: str = ""
    measure: Literal["count", "sum", "mean", "median", "min", "max", "distinct"] = "count"
    color: str = ""
    every: Every = "auto"
    bins: int = 20
    limit: int = 20
    """Categories on the axis: the ones with the highest values."""

    def explore(self, workspace: Workspace) -> Found:
        frame = self.frame(workspace)
        schema = frame.collect_schema()
        for name in filter(None, (self.x, self.y, self.color)):
            if name not in schema:
                raise DefinitionError(column_missing(name, schema))
        frame = frame.drop_nulls(self.x) if schema[self.x].is_numeric() or schema[self.x].is_temporal() else frame
        match self.kind:
            case "scatter":
                return Found(self.scatter(frame, schema))
            case "box":
                return Found(self.boxes(frame, schema))
            case _:
                return Found(self.measured(frame, schema))

    def measured(self, frame: pl.LazyFrame, schema: pl.Schema) -> ChartAnswer:
        """One value per place, and per color."""
        value = self.value(schema)
        axis = axis_of(frame, self.x, bins=self.bins, every=self.every, spaced=self.kind != "bar")
        color, series = self.colors(frame)
        data = frame.select(x=axis.place, value=pl.col(self.y or self.x), series=color)
        places, left_out = axis.places, 0
        if places is None:
            ranked = data.group_by("x").agg(value.alias("y")).sort("y", "x", descending=[True, False]).collect()["x"]
            places, left_out = ranked.head(self.limit).to_list(), max(len(ranked) - self.limit, 0)
            data = data.filter(pl.col("x").is_in(places))
        found = data.group_by("x", "series").agg(finite(value).alias("y")).collect()
        return self.answer(axis, places, found, series, frame, left_out=left_out)

    def value(self, schema: pl.Schema) -> pl.Expr:
        """What is measured, from the column `value`."""
        if self.kind == "histogram" or self.measure == "count":
            return pl.len()
        if not self.y:
            raise DefinitionError(f"Choose the column to take the {self.measure} of")
        if self.measure == "distinct":
            return pl.col("value").n_unique()
        numbers_only(schema, self.y, f"The {self.measure}")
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
        if not self.y:
            raise DefinitionError("Choose the column whose spread is shown")
        numbers_only(schema, self.y, "A box plot")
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
        if not self.y:
            raise DefinitionError("Choose a column for each axis")
        dtype = schema[self.x]
        timed = dtype == pl.Date or isinstance(dtype, pl.Datetime)
        if not timed:
            numbers_only(schema, self.x, "A scatter chart")
        numbers_only(schema, self.y, "A scatter chart")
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
        self,
        axis: Axis,
        places: list[Any],
        found: pl.DataFrame,
        series: list[str],
        frame: pl.LazyFrame,
        *,
        left_out: int,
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


def finite(value: pl.Expr) -> pl.Expr:
    """JSON has no word for what is infinite or no number."""
    value = value.cast(pl.Float64)
    return pl.when(value.is_finite()).then(value)


def points_of(found: pl.DataFrame) -> list[Point]:
    return [Point(**{**row, "x": written(row["x"])}) for row in found.iter_rows(named=True)]


def written(place: Any) -> Any:
    """A place as JSON holds it."""
    return place.isoformat() if isinstance(place, date) else place
