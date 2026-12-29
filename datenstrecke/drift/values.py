"""Which columns can be compared, and what stands for their values when they are."""

from dataclasses import dataclass
from typing import Literal, Self

import polars as pl

type Kind = Literal["number", "time", "category", "text"]

UNIQUE = 0.5
"""A text of which more than this share of the rows are different is free text."""
FEW = 100
"""Among fewer rows than this, nobody can tell free text from a category."""


@dataclass(frozen=True)
class Sides:
    """One column of the reference and of the rows that are judged, both as the column `value`."""

    kind: Kind
    before: pl.LazyFrame
    after: pl.LazyFrame

    @classmethod
    def of(cls, reference: pl.LazyFrame, frame: pl.LazyFrame, column: str) -> Self:
        types = [side.collect_schema()[column] for side in (reference, frame)]
        # A column without any value does not say what it is, but the other side does.
        types = [dtype for dtype in types if dtype != pl.Null]
        kind: Kind = "category"
        if all(dtype.is_numeric() for dtype in types):
            kind = "number"
        elif all(dtype in (pl.Date, pl.Datetime) for dtype in types):
            kind = "time"
        elif texts_free(reference, [column]):
            kind = "text"
        value = {
            # NaN counts as null, or it would be larger than every other number.
            "number": pl.col(column).cast(pl.Float64).fill_nan(None),
            "time": pl.col(column).cast(pl.Datetime("us")).cast(pl.Int64).cast(pl.Float64),
            # Every free text is new, so only its length can stay the same.
            "text": pl.col(column).cast(pl.String).str.len_chars().cast(pl.Float64),
            "category": pl.col(column).cast(pl.String),
        }[kind].alias("value")
        return cls(kind, reference.select(value), frame.select(value))

    @property
    def ordered(self) -> bool:
        return self.kind != "category"


def columns_shared(reference: pl.LazyFrame, frame: pl.LazyFrame) -> list[str]:
    """The columns of both sides whose distribution should stay the same.

    A time moves on with every build, and every new row has a free text of its own, so both only count where somebody
    names them.
    """
    before, after = reference.collect_schema(), frame.collect_schema()
    alike = (pl.String, pl.Boolean, pl.Categorical, pl.Enum)
    shared = [name for name, dtype in after.items() if name in before and (dtype.is_numeric() or dtype in alike)]
    free = texts_free(reference, shared)
    return [name for name in shared if name not in free]


def texts_free(reference: pl.LazyFrame, columns: list[str]) -> set[str]:
    """The texts of which hardly two are alike. Every new row has a value there that the reference does not know."""
    schema = reference.collect_schema()
    texts = [name for name in columns if schema[name] == pl.String]
    if not texts:
        return set()
    counts = reference.select(pl.col(texts).n_unique(), pl.len().alias("__rows")).collect().row(0, named=True)
    return {name for name in texts if counts["__rows"] >= FEW and counts[name] > counts["__rows"] * UNIQUE}
