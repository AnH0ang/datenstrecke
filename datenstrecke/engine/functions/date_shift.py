from typing import Literal

import polars as pl

STEPS = {"day": "d", "week": "w", "month": "mo", "quarter": "q", "year": "y"}


def date_shift(
    date: pl.Expr, by: pl.Expr | int, unit: Literal["day", "working_day", "week", "month", "quarter", "year"] = "day"
) -> pl.Expr:
    """Move a date forward, or back with a negative number. A working day is one from Monday to Friday."""
    number = (by if isinstance(by, pl.Expr) else pl.lit(by)).cast(pl.Int32)
    if unit != "working_day":
        return date.dt.offset_by(pl.format("{}" + STEPS[unit], number))
    # The next working day after a Saturday is Monday, and the one before it is Friday.
    ahead, back = date.dt.add_business_days(number, roll="backward"), date.dt.add_business_days(number, roll="forward")
    return pl.when(number > 0).then(ahead).when(number < 0).then(back).when(number == 0).then(date)
