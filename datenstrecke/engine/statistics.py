"""What a snapshot records about each of its columns."""

from typing import Any

import polars as pl
from pydantic import BaseModel


class Bin(BaseModel):
    label: str
    count: int


class ColumnStats(BaseModel):
    name: str
    type: str
    nulls: int
    distinct: int | None = None
    min: str | float | None = None
    max: str | float | None = None
    mean: float | None = None
    histogram: list[Bin] = []


def statistics(frame: pl.LazyFrame, rows: int) -> list[ColumnStats]:
    """Exact statistics: one scan for the numbers, and one per column for its histogram."""
    schema = frame.collect_schema()
    wanted = [pl.struct(numbers(name, dtype, rows)).alias(name) for name, dtype in schema.items()]
    found = frame.select(wanted).collect(engine="streaming").row(0, named=True) if wanted else {}
    return [
        ColumnStats.model_validate(
            {
                "name": name,
                "type": str(schema[name]),
                "histogram": histogram(frame, name, schema[name], values),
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
        found.append((column.n_unique() if rows <= 1_000_000 else column.approx_n_unique()).alias("distinct"))
    if dtype.is_numeric() or dtype.is_temporal() or dtype == pl.String:
        found += [column.min().alias("min"), column.max().alias("max")]
    if dtype.is_numeric():
        found.append(column.mean().alias("mean"))
    return found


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
    if low is None or not low < high:
        return []
    width = (high - low) / 20
    place = ((column.to_physical().cast(pl.Float64) - low) / width).floor().clip(0, 19).cast(pl.Int32)
    counts = dict(frame.select(place.alias("bin")).drop_nulls().group_by("bin").len().collect().iter_rows())
    starts = pl.Series([low + index * width for index in range(20)])
    if dtype.is_temporal():
        whole = starts.round().cast(pl.Int32 if dtype == pl.Date else pl.Int64)
        labels = [str(value) for value in whole.cast(dtype)]
    else:
        labels = [f"{value:.4g}" for value in starts]
    return [Bin(label=label, count=counts.get(index, 0)) for index, label in enumerate(labels)]
