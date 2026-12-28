"""The steps of time that a series can have, as data."""

from dataclasses import dataclass
from typing import Literal

import polars as pl

from datenstrecke.engine.learning.columns import DatePart

type Step = Literal[
    "minute", "5_minutes", "15_minutes", "30_minutes", "hour", "day", "week", "month", "quarter", "year"
]

DAY = 86_400


@dataclass(frozen=True)
class Pace:
    """One step of time, and what repeats at it."""

    number: int
    unit: str
    """As Polars calls it."""
    seconds: int
    """The length of the shortest one. A month can have 28 days."""
    word: str
    seasons: tuple[int, ...] = ()
    """After how many steps values are alike, the most usual number first."""
    parts: tuple[DatePart, ...] = ()
    """What of the date says something about the value."""

    def times(self, count: int) -> str:
        """So many steps, as Polars writes a duration."""
        return f"{count * self.number}{self.unit}"

    def said(self, count: int) -> str:
        """So many steps, as people say it."""
        return f"{count} {self.word}{'' if count == 1 else 's'}"


CLOCK: tuple[DatePart, ...] = ("hour", "weekday", "month")

PACES: dict[Step, Pace] = {
    "minute": Pace(1, "m", 60, "minute", (1440,), ("minute", *CLOCK)),
    "5_minutes": Pace(5, "m", 300, "step of 5 minutes", (288, 2016), ("minute", *CLOCK)),
    "15_minutes": Pace(15, "m", 900, "step of 15 minutes", (96, 672), ("minute", *CLOCK)),
    "30_minutes": Pace(30, "m", 1800, "step of 30 minutes", (48, 336), ("minute", *CLOCK)),
    "hour": Pace(1, "h", 3600, "hour", (24, 168), CLOCK),
    # A year has 364 days here, so that a Monday is compared with a Monday.
    "day": Pace(1, "d", DAY, "day", (7, 364), ("weekday", "day", "month")),
    "week": Pace(1, "w", 7 * DAY, "week", (52,), ("week", "month")),
    "month": Pace(1, "mo", 28 * DAY, "month", (12,), ("month",)),
    "quarter": Pace(3, "mo", 90 * DAY, "quarter", (4,), ("quarter",)),
    "year": Pace(1, "y", 365 * DAY, "year"),
}


def pace_guess(rows: pl.DataFrame, time: str, series: list[str]) -> Step:
    """The step that most rows are apart from the one before in their series."""
    moments = rows.select(*series, pl.col(time).cast(pl.Datetime("us"))).unique().sort(*series, time, nulls_last=True)
    apart = pl.col(time).diff()
    usual = moments.select((apart.over(series) if series else apart).dt.total_seconds()).to_series().median()
    fitting = [name for name, pace in PACES.items() if isinstance(usual, float | int) and pace.seconds <= usual]
    return fitting[-1] if fitting else "day" if rows.schema[time] == pl.Date else "minute"
