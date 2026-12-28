"""What the calendar says about the steps of a forecast."""

from datetime import timedelta
from importlib.util import find_spec
from typing import Any

import polars as pl

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.forecasting.timeline import Timeline
from datenstrecke.engine.learning.preparation import PARTS


def country_find(code: str) -> Any:
    """The holidays of a country, or of a part of it, such as DE or DE-BY."""
    if find_spec("holidays") is None:
        message = "The project has no package holidays. Add it with `uv add holidays`"
        raise DefinitionError(message, field="holidays")
    import holidays

    country, _, part = code.partition("-")
    try:
        return holidays.country_holidays(country, subdiv=part or None)
    except NotImplementedError as error:
        known = holidays.list_supported_countries()
        parts = f" Its parts are {', '.join(known[country])}" if known.get(country) else ""
        message = f"There are no holidays for {code}. Write a country as DE and a part of it as DE-BY.{parts}"
        raise DefinitionError(message, field="holidays") from error


def calendar_build(timeline: Timeline, times: pl.Series) -> pl.DataFrame:
    """The columns that every series shares: the parts of the date, and how many holidays there are."""
    name, pace = timeline.time, timeline.pace
    quoted = '"' + name.replace('"', '""') + '"'
    frame = times.to_frame()
    parts = {part: PARTS[part].replace("?", quoted) for part in pace.parts}
    columns = ", ".join(f'CAST({formula} AS DOUBLE) AS "{part.replace("_", " ")}"' for part, formula in parts.items())
    found = frame.sql(f"SELECT {columns} FROM self") if parts else pl.DataFrame({"": [0] * len(times)}).select([])
    found = found.rename({column: f"{name} ({column})" for column in found.columns})
    if not timeline.holidays:
        return found
    # People prepare for a holiday, and they come back from it.
    around = {"holidays": 0, "holidays just before": -1, "holidays just after": 1}
    counts = {label: holidays_count(timeline, times.dt.offset_by(pace.times(apart))) for label, apart in around.items()}
    return found.with_columns(count.alias(f"{name} ({label})") for label, count in counts.items())


def holidays_count(timeline: Timeline, times: pl.Series) -> pl.Series:
    """How many days of each step are a holiday somewhere. A step that is shorter than a day counts the day."""
    pace, countries = timeline.pace, [country_find(code) for code in timeline.holidays]
    starts = times.dt.truncate(pace.times(1) if pace.unit not in ("m", "h") else "1d").dt.date()
    days = pl.date_range(starts.min(), starts.max() + timedelta(days=366), eager=True)  # type: ignore[operator]
    free = [day for day in days if any(day in country for country in countries)]
    if pace.unit in ("m", "h"):
        return starts.is_in(free).cast(pl.Float64)
    counted = pl.DataFrame({"day": free}, schema={"day": pl.Date}).select(
        start=pl.col("day").dt.truncate(pace.times(1))
    )
    joined = (
        starts.alias("start")
        .to_frame()
        .join(counted.group_by("start").len(), on="start", how="left", maintain_order="left")
    )
    return joined["len"].fill_null(0).cast(pl.Float64)
