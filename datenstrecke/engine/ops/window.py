from typing import Annotated, Any, Literal, Self

from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, Order
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.order import order_read

RANKS = {"rank", "dense_rank"}


class Term(BaseSpec):
    """One new column of a window."""

    function: Literal[
        "row_number", "rank", "dense_rank", "lag", "lead", "difference",
        "running_sum", "running_mean", "running_min", "running_max",
        "moving_sum", "moving_mean", "moving_min", "moving_max",
        "sum", "mean", "min", "max", "count", "share",
    ]  # fmt: skip
    column: Column | None = Field(default=None, description="What it is computed from. A number of rows needs none")
    rows: PositiveInt | None = Field(
        default=None, description="How many rows back or ahead, or how many rows a moving value covers"
    )

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.column is None and self.function not in {"row_number", "count", *RANKS}:
            raise ValueError(f"{self.function} needs a column")
        if self.rows is None and self.function.startswith("moving_"):
            raise ValueError(f"{self.function} needs rows, the number of rows that it covers")
        return self

    def value(self, pl: Any, by: list[str], order: list[str]) -> Any:
        """The expression, for rows that are sorted already."""
        kind, _, what = self.function.partition("_")
        column: Any = self.column and pl.col(self.column)
        place = pl.int_range(pl.len())
        match kind:
            case "row":
                found = place + 1
            case "rank":
                # Rows that are equal in the order follow each other, and all get the number of the first one.
                return over(place, by) - place.over([*by, *order]) + 1
            case "dense":
                found = pl.struct(order).rle_id() + 1
            case "lag" | "lead":
                found = column.shift((self.rows or 1) * (1 if kind == "lag" else -1))
            case "difference":
                found = column - column.shift(self.rows or 1)
            case "running" if what == "mean":
                found = (column.cum_sum() / column.cum_count()).forward_fill()
            case "running":
                found = getattr(column, f"cum_{what}")().forward_fill()
            case "moving":
                found = getattr(column, f"rolling_{what}")(window_size=self.rows, min_samples=1)
            case "count":
                found = pl.len()
            case "share":
                found = column / column.sum()
            case _:
                found = getattr(column, kind)()
        return over(found, by)


def over(value: Any, by: list[str]) -> Any:
    return value.over(by) if by else value


class Windowing(BaseSpec):
    by: list[Column] = Field(default=[], description="Columns that form a group. Empty takes all rows as one")
    order: Order = Field(default=[], description="The order of the rows. Empty leaves them as they are")
    add: Annotated[dict[str, Term], Field(min_length=1, description="New column to what it holds")]

    @model_validator(mode="after")
    def ranked(self) -> Self:
        if not self.order and any(term.function in RANKS for term in self.add.values()):
            raise ValueError("A rank needs order, which says what is ranked")
        return self


class Window(BaseBuiltOp):
    window: Windowing = Field(description="Computes from other rows of the group, and keeps every row")

    def build(self, kit: Kit) -> Any:
        spec, (order, options) = self.window, order_read(self.window.order)
        new = [term.value(kit.pl, spec.by, order).alias(name) for name, term in spec.add.items()]
        if not order:
            return kit.lf.with_columns(new)
        rows = kit.lf.with_row_index("__row").sort(order, **options)
        return rows.with_columns(new).sort("__row").drop("__row")
