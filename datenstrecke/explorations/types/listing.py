from collections import Counter
from collections.abc import Iterator
from typing import Any

import polars as pl
from pydantic import BaseModel, Field

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec, unset
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.cell_color import CellColor
from datenstrecke.explorations.types.total import Total

PLACE, FIRST = "datenstrecke:place", "datenstrecke:first"
"""Columns for a moment: where a row stands, and where the first one with the same value stands."""


class TotalAnswer(BaseModel):
    column: str
    measure: str
    value: float | None


class Subtotal(BaseModel):
    """The totals of the rows with one value."""

    after: int
    """How many of the rows that are shown stand above it."""
    column: str
    totals: list[TotalAnswer]


class ListingAnswer(BaseModel):
    total: int
    """All rows, also the ones that are not shown."""
    wholes: dict[str, float | None] = {}
    """The sum of all rows, for each column that is shown as its share of it."""
    totals: list[TotalAnswer] = []
    subtotals: list[Subtotal] = []


class Listing(BaseSpec):
    """Which rows a table shows, and what it says about all of them."""

    rows: int = Field(default=20, ge=1, le=500, description="How many rows it shows at most")
    shares: list[str] = Field(
        default=[],
        exclude_if=unset,
        description="Columns of numbers that are shown as their share of the total of all rows",
    )
    totals: list[Total] = Field(
        default=[],
        exclude_if=unset,
        description="The last row: a number for all rows, also the ones that are not shown",
    )
    subtotals: str = Field(
        default="", exclude_if=unset, description="A column. The rows with the same value have totals of their own"
    )
    colors: list[CellColor] = Field(
        default=[], exclude_if=unset, description="Colors of cells. The first rule that fits a cell counts"
    )

    def problems(self) -> Iterator[tuple[str, str]]:
        """Fields that don't fit together, each with a message."""
        twice = [name for name, times in Counter(total.column for total in self.totals).items() if times > 1]
        if twice:
            yield "totals", f"{twice[0]} has two totals, and there is room for one"
        if self.subtotals and not self.totals:
            yield "subtotals", "Choose in totals which columns have subtotals"

    def read(self, frame: pl.LazyFrame) -> tuple[ListingAnswer, pl.DataFrame]:
        """The numbers of the table and its rows."""
        for field, message in self.problems():
            raise DefinitionError(message, field=field)
        for color in self.colors:
            color.check(frame)
        schema = frame.collect_schema()
        if self.subtotals and self.subtotals not in schema:
            raise DefinitionError(column_missing(self.subtotals, schema), field="subtotals")
        # Named by their place, because a column can have any name.
        shares = {f"s{at}": Total(column=name).expression(schema, "shares") for at, name in enumerate(self.shares)}
        totals = {f"t{at}": total.expression(schema, "totals") for at, total in enumerate(self.totals)}
        groups = self.groups(frame, totals) if self.subtotals else None
        shown = frame if groups is None else self.together(frame, groups)
        counted = frame.select(pl.len().alias("rows"), **shares, **totals)
        page, summed = pl.collect_all([shown.head(self.rows), counted], engine="streaming")
        found = summed.row(0, named=True)
        answer = ListingAnswer(
            total=found["rows"],
            wholes=dict(zip(self.shares, (found[key] for key in shares), strict=True)),
            totals=self.totals_of(found),
            subtotals=[] if groups is None else [*self.subtotals_of(groups, page.height)],
        )
        return answer, page

    def groups(self, frame: pl.LazyFrame, totals: dict[str, pl.Expr]) -> pl.DataFrame:
        """The values that can be shown, in the order of their first row, with how many rows and which totals each has.

        Each has a row at least, so no more of them than rows can be shown.
        """
        grouped = frame.with_row_index(PLACE).group_by(pl.col(self.subtotals).alias("value"))
        found = grouped.agg(pl.col(PLACE).min().alias(FIRST), pl.len().alias("rows"), **totals)
        return found.sort(FIRST).head(self.rows).collect(engine="streaming")

    def together(self, frame: pl.LazyFrame, groups: pl.DataFrame) -> pl.LazyFrame:
        """The rows with the same value below each other, otherwise in the order that they have."""
        firsts = groups.lazy().select("value", FIRST)
        placed = frame.with_row_index(PLACE).join(
            firsts, left_on=self.subtotals, right_on="value", nulls_equal=True, maintain_order="left"
        )
        return placed.sort(FIRST, PLACE).drop(FIRST, PLACE)

    def subtotals_of(self, groups: pl.DataFrame, shown: int) -> Iterator[Subtotal]:
        """One below the rows of each value. The last value can have more rows than there is room for."""
        above = 0
        for group in groups.iter_rows(named=True):
            if above >= shown:
                return
            above = min(above + group["rows"], shown)
            yield Subtotal(after=above, column=self.subtotals, totals=self.totals_of(group))

    def totals_of(self, found: dict[str, Any]) -> list[TotalAnswer]:
        return [
            TotalAnswer(column=total.column, measure=total.measure, value=found[f"t{at}"])
            for at, total in enumerate(self.totals)
        ]
