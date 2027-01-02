"""Numbers with a sign between their thousands, such as 1.234,50. Polars reads them as text."""

from typing import Literal, get_args

import polars as pl

from datenstrecke.core.exceptions import DefinitionError

type Thousands = Literal[".", ",", " ", "'"]

SIGNS = {".": r"\.", ",": ",", " ": r"\s", "'": "['’]"}
"""What stands for a sign in a pattern. A blank is often one that doesn't break."""


def amount_pattern(thousands: str, decimal: str) -> str:
    """What a whole cell with such a number looks like. A zero starts no thousands, so 0.123 is none."""
    grouped = rf"[1-9]\d{{0,2}}(?:{SIGNS[thousands]}\d{{3}})+"
    return rf"^\s*[+-]?(?:{grouped}|\d+)(?:{SIGNS[decimal]}\d+)?\s*$"


def amounts_read(
    frame: pl.LazyFrame, *, thousands: str, decimal: str, rows: int | None, keep: list[str]
) -> pl.LazyFrame:
    """The columns of text that hold only such numbers in their first rows, as numbers.

    Polars tells the other types from as many rows. A later value that doesn't fit is an error there as well.
    """
    if thousands not in SIGNS or thousands == decimal:
        known = ", ".join(repr(sign) for sign in get_args(Thousands.__value__) if sign != decimal)
        raise DefinitionError(f"thousands is one of {known} here, not {thousands!r}", field="options")
    texts = [name for name, kind in frame.collect_schema().items() if kind == pl.String and name not in keep]
    if not texts:
        return frame
    sample = frame.select(texts)
    first = (sample if rows is None else sample.head(rows)).collect()
    pattern = amount_pattern(thousands, decimal)
    found = [
        column.name
        for column in first.iter_columns()
        if column.null_count() < len(column) and column.drop_nulls().str.contains(pattern).all()
    ]
    return frame.with_columns(amount_parsed(pl.col(name), thousands, decimal) for name in found)


def amount_parsed(text: pl.Expr, thousands: str, decimal: str) -> pl.Expr:
    plain = text.str.replace_all(rf"{SIGNS[thousands]}|\s", "")
    return plain.str.replace(decimal, ".", literal=True).cast(pl.Float64)
