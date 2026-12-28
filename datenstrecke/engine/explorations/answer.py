"""The numbers behind a chart, as JSON holds them."""

from datetime import date
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel


class Point(BaseModel):
    x: str | float | None = None
    y: float | None = None
    series: str = ""
    row: str | float | None = None
    """For a heat map: the place on the vertical axis."""
    low: float | None = None
    q25: float | None = None
    q75: float | None = None
    high: float | None = None


class RowAxis(BaseModel):
    """The vertical axis of a heat map. It says what the answer says about the horizontal one."""

    axis: Literal["category", "number", "time"]
    places: list[str | float]
    step: float | None = None
    every: str = ""
    left_out: int = 0


class ChartAnswer(BaseModel):
    axis: Literal["category", "number", "time"]
    places: list[str | float]
    """Every place on the axis, in order. Empty for a scatter chart and for a key figure."""
    step: float | None = None
    """How wide a place is, where numbers were put into bins."""
    every: str = ""
    row_axis: RowAxis | None = None
    series: list[str] = []
    points: list[Point]
    rows: int
    """Rows that the chart is made of."""
    drawn: int | None = None
    """For a scatter chart: how many of them it shows."""
    left_out: int = 0
    """Categories that did not fit on the axis."""


def finite(value: pl.Expr) -> pl.Expr:
    """JSON has no word for what is infinite or no number."""
    value = value.cast(pl.Float64)
    return pl.when(value.is_finite()).then(value)


def points_of(found: pl.DataFrame) -> list[Point]:
    places = [name for name in ("x", "row") if name in found.columns]
    return [Point(**{**row, **{name: written(row[name]) for name in places}}) for row in found.iter_rows(named=True)]


def written(place: Any) -> Any:
    """A place as JSON holds it."""
    return place.isoformat() if isinstance(place, date) else place
