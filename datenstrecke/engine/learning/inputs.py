"""What is kept of the rows that a model learned from, so that single predictions can be tried and explained later."""

import polars as pl

from datenstrecke.engine.learning.model import ModelInput
from datenstrecke.engine.learning.moments import moment_shown
from datenstrecke.engine.learning.numbers import rounded

SAMPLE = 500
CHOICES = 20


def sample_take(frame: pl.DataFrame, rows: int = SAMPLE) -> pl.DataFrame:
    """The same random rows on every build."""
    return frame if frame.height <= rows else frame.sample(rows, seed=0, shuffle=True)


def inputs_describe(frame: pl.DataFrame, features: list[str]) -> list[ModelInput]:
    """What a form shows for each feature: a value to start with, and what else there is."""
    found = []
    for name in features:
        column, kind = frame[name], str(frame.schema[name])
        frequent = column.drop_nulls().value_counts(sort=True)[name].head(CHOICES).to_list()
        if column.dtype in (pl.Date, pl.Datetime):
            # The middle one of the values, because no day is frequent.
            days = column.drop_nulls().sort()
            typical = moment_shown(days[len(days) // 2], column.dtype) if len(days) else None
            found.append(ModelInput(name=name, type=kind, typical=typical))
        elif column.dtype in (pl.String, pl.Categorical, pl.Enum):
            choices = [str(value) for value in frequent]
            found.append(ModelInput(name=name, type=kind, typical=choices[0] if choices else None, choices=choices))
        elif not column.dtype.is_numeric() or not frequent:
            found.append(ModelInput(name=name, type=kind, typical=frequent[0] if frequent else None))
        else:
            # The nearest value that exists, because half a purchase does not.
            low, middle, high = column.min(), column.quantile(0.5, "nearest"), column.max()
            typical = int(middle) if column.dtype.is_integer() else rounded(middle)  # type: ignore[arg-type]
            found.append(ModelInput(name=name, type=kind, typical=typical, min=float(low), max=float(high)))  # type: ignore[arg-type]
    return found
