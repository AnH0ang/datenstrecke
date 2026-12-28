"""What a model says when two features change at once and everything else stays."""

from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.effects import values_tried
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded

PLACES = 10
"""How many values of each feature are tried. The model predicts every row for each pair of them."""


class Pair(BaseModel):
    """The average prediction for each pair of values."""

    features: tuple[str, str]
    values: tuple[list[float | str], list[float | str]]
    average: dict[str, list[list[float]]]
    """By outcome: one list for each value of the second feature, with a number for each value of the first."""


def pair_compute(model: Model, frame: pl.DataFrame, first: str, second: str) -> Pair:
    tried = {name: places_of(frame[name]) for name in (first, second)}
    grid = [(across, up) for up in tried[second] for across in tried[first]]
    rows = pl.concat(
        frame.with_columns(
            pl.lit(across).cast(frame.schema[first], strict=False).alias(first),
            pl.lit(up).cast(frame.schema[second], strict=False).alias(second),
        )
        for across, up in grid
    )
    outputs = model.outputs(rows).reshape(len(tried[second]), len(tried[first]), frame.height, -1).mean(axis=2)
    return Pair(
        features=(first, second),
        values=([value_shown(value) for value in tried[first]], [value_shown(value) for value in tried[second]]),
        average={
            label: [[rounded(value) for value in line] for line in outputs[:, :, index]]
            for index, label in enumerate(model.outcomes)
        },
    )


def places_of(column: pl.Series) -> list[Any]:
    """Up to ten values that stand for the whole column."""
    found = values_tried(column)
    if not found:
        raise StepError(f"{column.name} is empty in the rows that the model learned from")
    step = (len(found) - 1) / (PLACES - 1)
    return found if len(found) <= PLACES else [found[round(place * step)] for place in range(PLACES)]


def value_shown(value: Any) -> float | str:
    if isinstance(value, bool):
        return str(value).lower()
    return rounded(value) if isinstance(value, int | float) else str(value)
