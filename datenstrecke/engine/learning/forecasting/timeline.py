"""What a forecast is about."""

from datetime import datetime
from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.forecasting.paces import PACES, Pace, Step, pace_guess

type Missing = Literal["linear", "last", "zero", "empty"]
type Aggregate = Literal["sum", "mean", "min", "max", "last"]


class Timeline(BaseModel):
    """Which columns mean what, and how far the model looks ahead. What only the rows can tell is filled by them."""

    time: str
    target: str
    series: list[str] = []
    """The columns that tell the series apart. Without one, all rows are a single series."""
    horizon: int
    """How many steps are forecast."""
    gap: int = 0
    """How many steps between the last known value and the first forecast are left out."""
    known: list[str] = []
    """Columns whose values are known for the steps to come."""
    observed: list[str] = []
    """Columns that are only known up to the last value."""
    holidays: list[str] = []
    aggregate: Aggregate | None = None
    missing: Missing = "linear"
    every: Step | None = None
    season: int = 0
    """After how many steps values are alike. 1 is for a series without a season, and 0 for not known yet."""
    seasons: list[int] = []
    """Longer ones that count as well, such as the year of a daily series."""
    lags: list[int] = []
    windows: list[int] = []
    shift: str = ""
    """How far the times of the rows are from the start of their step. `end` is for the last day of a month."""
    until: datetime | None = None
    """The last value that the model learned from."""

    @property
    def pace(self) -> Pace:
        assert self.every
        return PACES[self.every]

    @property
    def ahead(self) -> int:
        """How many steps after the last known value the forecast ends."""
        return self.gap + self.horizon

    @property
    def needed(self) -> list[str]:
        """The columns that a forecast reads, without the target."""
        return [self.time, *self.series, *self.known, *self.observed]

    def resolved(self, rows: pl.DataFrame) -> "Timeline":
        """The same with everything that the rows tell. What somebody has written down stays."""
        every = self.every or pace_guess(rows, self.time, self.series)
        pace = PACES[every]
        start = pl.col(self.time).dt.truncate(pace.times(1))
        ends = rows.select(start.min().alias("first"), start.max().alias("last")).row(0)
        length = (ends[1] - ends[0]).total_seconds() / pace.seconds
        # A season is only seen in rows that hold it twice, after the steps of one forecast were taken away.
        fitting = [season for season in pace.seasons if 2 * season + self.ahead <= length]
        season = self.season or (fitting[0] if fitting else 1)
        lags = self.lags or list(range(1, (season if 1 < season <= 14 else 3) + 1))
        usual = season if season > 1 else 4
        windows = self.windows or [usual, 4 * usual]
        found = {
            "every": every,
            "season": season,
            "seasons": [other for other in fitting if other > season],
            "lags": sorted(lags),
            "windows": sorted(windows),
            "shift": shift_find(rows[self.time], pace),
        }
        return self.model_copy(update=found)


def shift_find(times: pl.Series, pace: Pace) -> str:
    """Whether all rows stand at the same place of their step, so that a forecast can name its times like them."""
    column = pl.col(times.name)
    start = column.dt.truncate(pace.times(1))
    apart = (column - start).dt.total_microseconds()
    # Months are of different length, so their last days are not equally far from the first ones.
    end = start.dt.offset_by(pace.times(1)).dt.offset_by("-1d")
    low, high, ended = (
        times.to_frame()
        .select(apart.min().alias("low"), apart.max().alias("high"), (column == end).all().alias("ended"))
        .row(0)
    )
    if low != high:
        return "end" if ended else ""
    days, rest = divmod(low or 0, 86_400_000_000)
    return "".join([f"{days}d" if days else "", f"{rest}us" if rest else ""])
