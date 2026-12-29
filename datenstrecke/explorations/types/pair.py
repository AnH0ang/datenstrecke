"""Two tables side by side, row by row."""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

import polars as pl

ROWS = 5_000_000
"""Rows that are put side by side at once. Larger tables are divided by their keys, so that they fit into memory."""
NOISE = 1e-12
"""The same sum can end differently from one build to the next, because the order of its rows is not fixed."""
OLD, NEW = "__before", "__after"


@dataclass(frozen=True)
class Pair:
    """Two tables whose rows belong together when all their keys are equal. A missing key equals a missing key."""

    before: pl.LazyFrame
    after: pl.LazyFrame
    keys: list[str]
    tolerance: float
    parts: int = 1

    @cached_property
    def types(self) -> dict[str, tuple[pl.DataType, pl.DataType]]:
        """The columns that both tables have, with the type that each has there."""
        old = self.before.collect_schema()
        return {name: (old[name], dtype) for name, dtype in self.after.collect_schema().items() if name in old}

    @cached_property
    def shared(self) -> list[str]:
        """The columns of both tables whose values can be compared, without the keys."""
        return [name for name, types in self.types.items() if name not in self.keys and comparable(*types)]

    @cached_property
    def differs(self) -> dict[str, pl.Expr]:
        """Of a row that both tables have: whether the values of a column are not the same."""
        return {name: ~equal(at, *self.types[name], self.tolerance) for at, name in enumerate(self.shared)}

    @property
    def any_differs(self) -> pl.Expr:
        return pl.any_horizontal(pl.lit(value=False), *self.differs.values())

    @property
    def named(self) -> list[pl.Expr]:
        """The keys, in types that are the same for both tables."""
        return [
            pl.col(name) if old == new else pl.col(name).cast(common(old, new))
            for name, (old, new) in ((name, self.types[name]) for name in self.keys)
        ]

    def part(self, frame: pl.LazyFrame, index: int) -> pl.LazyFrame:
        """The rows of one part. The same key is in the same part of both tables."""
        return frame if self.parts == 1 else frame.filter(pl.struct(self.named).hash() % self.parts == index)

    def repeated(self, frame: pl.LazyFrame) -> int:
        """How many rows have the key of an earlier one."""
        found = pl.len() - pl.struct(self.named).n_unique()
        parts = [self.part(frame, index).select(found) for index in range(self.parts)]
        return sum(part.collect(engine="streaming").item() for part in parts)

    def both(self) -> Iterator[pl.LazyFrame]:
        """Every key of the two tables, part by part. `__before` and `__after` say which of them has it."""
        for index in range(self.parts):
            old, new = (
                self.part(frame, index).select(
                    *self.named,
                    *(pl.col(name).alias(f"{side}{at}") for at, name in enumerate(self.shared)),
                    pl.lit(value=True).alias(side),
                )
                for frame, side in ((self.before, OLD), (self.after, NEW))
            )
            joined = old.join(new, on=self.keys, how="full", nulls_equal=True, coalesce=True)
            yield joined.with_columns(pl.col(OLD, NEW).fill_null(value=False))

    def alone(self, frame: pl.LazyFrame, other: pl.LazyFrame) -> Iterator[pl.LazyFrame]:
        """The rows of one table whose key the other one does not have, part by part."""
        for index in range(self.parts):
            keys = self.part(other, index).select(self.named)
            yield self.part(frame, index).join(
                keys, left_on=self.named, right_on=self.keys, how="anti", nulls_equal=True
            )

    def changed(self, column: str = "") -> Iterator[pl.LazyFrame]:
        """The rows that both tables have with other values, part by part: any of them, or the one of a column.

        A column has its new value under its own name and the old one under its name with `__before`. The list
        `__differs` names the columns that are not the same in a row.
        """
        found = self.differs[column] if column else self.any_differs
        names = [
            pl.lit(None, pl.String),
            *(pl.when(differs).then(pl.lit(name)) for name, differs in self.differs.items()),
        ]
        order = sorted(range(len(self.shared)), key=lambda at: self.shared[at] != column)
        for joined in self.both():
            yield joined.filter(pl.col(OLD) & pl.col(NEW) & found).select(
                *self.keys,
                *(pl.col(f"{NEW}{at}").alias(self.shared[at]) for at in order),
                *(pl.col(f"{OLD}{at}").alias(f"{self.shared[at]}{OLD}") for at in order),
                pl.concat_list(names).list.drop_nulls().alias("__differs"),
            )


def comparable(old: pl.DataType, new: pl.DataType) -> bool:
    """Lists, structs and bytes are only compared with their own type. Everything else can be read as a text."""
    return old == new or not (old.is_nested() or new.is_nested() or pl.Binary in (old, new))


def common(old: pl.DataType, new: pl.DataType) -> pl.DataType:
    """The type in which values of two types are compared."""
    if old.is_integer() and new.is_integer():
        return pl.Int128()
    if old.is_numeric() and new.is_numeric():
        return pl.Float64()
    if all(dtype == pl.Date or isinstance(dtype, pl.Datetime) for dtype in (old, new)):
        return pl.Datetime("us")
    return pl.String()


def equal(at: int, old: pl.DataType, new: pl.DataType, tolerance: float) -> pl.Expr:
    """Whether the two values of a column are the same. Floating-point numbers may differ a little."""
    before, after = pl.col(f"{OLD}{at}"), pl.col(f"{NEW}{at}")
    if old != new:
        before, after = before.cast(common(old, new)), after.cast(common(old, new))
    same = before.eq_missing(after)
    if not (old.is_numeric() and new.is_numeric() and (old.is_float() or new.is_float())):
        return same
    largest = pl.max_horizontal(before.abs(), after.abs())
    near = (before - after).abs() <= pl.max_horizontal(pl.lit(tolerance), largest * NOISE)
    return same | (near & largest.is_finite()).fill_null(value=False)
