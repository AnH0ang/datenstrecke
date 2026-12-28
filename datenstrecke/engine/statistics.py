"""What a snapshot records about each of its columns."""

import math
from typing import Any

import polars as pl
from pydantic import BaseModel

EXACT = 1_000_000
"""Up to this many rows everything is exact. Above it, distinct values and quantiles are estimates."""
QUANTILES = {"q05": 0.05, "q25": 0.25, "median": 0.5, "q75": 0.75, "q95": 0.95}


class Bin(BaseModel):
    label: str
    count: int


class ColumnStats(BaseModel):
    name: str
    type: str
    nulls: int
    nans: int = 0
    """Values that are no number. The mean and what follows it don't count them."""
    distinct: int | None = None
    min: str | float | None = None
    max: str | float | None = None
    mean: float | None = None
    std: float | None = None
    zeros: int | None = None
    q05: float | None = None
    q25: float | None = None
    median: float | None = None
    q75: float | None = None
    q95: float | None = None
    outliers: int | None = None
    """Values further from the middle half than 1.5 times its width. None where the middle half is one value."""
    histogram: list[Bin] = []


def statistics(frame: pl.LazyFrame, rows: int) -> list[ColumnStats]:
    """What a snapshot says about its columns, from a few scans and one more per column for its histogram."""
    schema = frame.collect_schema()
    wanted = [pl.struct(numbers(name, dtype, rows)).alias(name) for name, dtype in schema.items()]
    found = frame.select(wanted).collect(engine="streaming").row(0, named=True) if wanted else {}
    spread = quantiles(frame, rows)
    far = outliers(frame, spread)
    return [
        ColumnStats.model_validate(
            {
                "name": name,
                "type": str(schema[name]),
                "histogram": histogram(frame, name, schema[name], values),
                "outliers": far.get(name),
                **spread.get(name, {}),
                **{key: scalar(value) for key, value in values.items()},
            }
        )
        for name, values in found.items()
    ]


def numbers(name: str, dtype: pl.DataType, rows: int) -> list[pl.Expr]:
    """What can be computed for a type. Each expression has the name of its field in `ColumnStats`."""
    column = pl.col(name)
    found = [column.null_count().alias("nulls")]
    if not dtype.is_nested():
        found.append((column.n_unique() if rows <= EXACT else column.approx_n_unique()).alias("distinct"))
    if dtype.is_numeric() or dtype.is_temporal() or dtype == pl.String:
        found += [column.min().alias("min"), column.max().alias("max")]
    if dtype.is_numeric():
        value = decimal(name)
        found += [value.mean().alias("mean"), value.std().alias("std"), (column == 0).sum().alias("zeros")]
    if dtype.is_float():
        found.append(column.is_nan().sum().alias("nans"))
    return found


def quantiles(frame: pl.LazyFrame, rows: int) -> dict[str, dict[str, float | None]]:
    """The quantiles of every column of numbers. They need the values in memory, so many rows are thinned out."""
    values = {name: decimal(name) for name, dtype in frame.collect_schema().items() if dtype.is_numeric()}
    if not values:
        return {}
    wanted = [
        pl.struct(value.quantile(share, "linear").alias(key) for key, share in QUANTILES.items()).alias(name)
        for name, value in values.items()
    ]
    return frame.gather_every(max(rows // EXACT, 1)).select(wanted).collect().row(0, named=True)


def outliers(frame: pl.LazyFrame, spread: dict[str, dict[str, float | None]]) -> dict[str, int]:
    """How many values lie outside the fences of Tukey, by column."""
    wanted = []
    for name, values in spread.items():
        low, high = values["q25"], values["q75"]
        # A flag that is nearly always 0 has no spread, and its ones are no outliers.
        if low is not None and high is not None and low < high:
            reach = 1.5 * (high - low)
            wanted.append((~decimal(name).is_between(low - reach, high + reach)).sum().alias(name))
    return frame.select(wanted).collect(engine="streaming").row(0, named=True) if wanted else {}


def decimal(name: str) -> pl.Expr:
    """A column of numbers as floats, with null for what is no number."""
    return pl.col(name).cast(pl.Float64).fill_nan(None)


def scalar(value: Any) -> str | float | None:
    """A value as JSON can hold it."""
    return value if value is None or isinstance(value, int | float) else str(value)


def histogram(frame: pl.LazyFrame, name: str, dtype: pl.DataType, values: dict[str, Any]) -> list[Bin]:
    """Equal-width bins for numbers and times, the most frequent values for text."""
    column = pl.col(name)
    if dtype.is_nested() or dtype == pl.Binary:
        return []
    if not (dtype.is_numeric() or dtype.is_temporal()):
        counts = frame.drop_nulls(name).group_by(column.cast(pl.String).alias("label")).len("count")
        top = counts.sort("count", "label", descending=[True, False]).limit(10).collect()
        return [Bin(**row) for row in top.iter_rows(named=True)]
    ends = pl.Series([values["min"], values["max"]], dtype=dtype).to_physical().cast(pl.Float64)
    low, high = ends
    if dtype.is_float():
        # What is infinite or no number has no place in bins of equal width.
        frame = frame.filter(column.is_finite())
        if low is not None and math.isinf(high - low):
            low, high = frame.select(column.min().alias("low"), column.max().alias("high")).collect().row(0)
    if low is None or not low < high or math.isinf(high - low):
        return []
    # A day can't be divided, so fewer days than bins have one each.
    bins, width = 20, (high - low) / 20
    if dtype == pl.Date and high - low < 20:
        bins, width = round(high - low) + 1, 1
    place = ((column.to_physical().cast(pl.Float64) - low) / width).floor().clip(0, bins - 1).cast(pl.Int32)
    counts = dict(frame.select(place.alias("bin")).drop_nulls().group_by("bin").len().collect().iter_rows())
    starts = pl.Series([low + index * width for index in range(bins)])
    if dtype.is_temporal():
        whole = starts.round().cast(pl.Int32 if dtype == pl.Date else pl.Int64)
        labels = [str(value) for value in whole.cast(dtype)]
    else:
        labels = [f"{value:.4g}" for value in starts]
    return [Bin(label=label, count=counts.get(index, 0)) for index, label in enumerate(labels)]
