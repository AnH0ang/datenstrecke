"""What each feature does to the predictions of many rows: Shapley values and partial dependence."""

from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.moments import moment_shown
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.learning.shapley import contributions

PLACES = 20
"""How many values of a feature are tried."""
LINES = 25
"""How many single rows are drawn beside the average."""


class Effect(BaseModel):
    """The Shapley values of one feature."""

    feature: str
    average: float
    """The average size of its effect, whatever the direction."""
    points: list[tuple[float, float | None]] = []
    """The effect on single rows, each with the rank of the value from 0 to 1. A category has no rank."""


class Dependence(BaseModel):
    """What the model says when one feature takes other values and everything else stays."""

    feature: str
    values: list[float | str]
    average: dict[str, list[float]]
    """By outcome: a class, or the empty name for a single output."""
    lines: list[list[float]] = []
    """The same for single rows, as long as there is one outcome."""


def effects_compute(model: Model, frame: pl.DataFrame) -> list[Effect]:
    rows = model.matrix(frame)
    _, shares = contributions(model.outputs, rows, rows)
    single, found = shares.shape[2] == 1, []
    for index, name in enumerate(model.features):
        ranks: list[Any] = [None] * rows.height
        if rows.schema[name].is_numeric() or rows.schema[name].is_temporal():
            ranks = (rows[name].rank("average") / max(rows[name].count(), 1)).round(3).to_list()
        points = [(rounded(share), rank) for share, rank in zip(shares[:, index, 0], ranks, strict=True)]
        # What one of several classes gains, the others lose, so every change would count twice.
        average = rounded(abs(shares[:, index]).sum(axis=1).mean() / (1 if single else 2))
        found.append(Effect(feature=name, average=average, points=points if single else []))
    return sorted(found, key=lambda item: -item.average)


def values_tried(column: pl.Series) -> list[Any]:
    """Values that stand for the whole column: all of a few, the most frequent texts, or evenly spread ones."""
    known = column.drop_nulls()
    if known.n_unique() <= PLACES // 2:
        return known.unique().sort().to_list()
    if not (known.dtype.is_numeric() or known.dtype.is_temporal()):
        return known.value_counts(sort=True)[known.name].head(PLACES // 2).to_list()
    # The outermost 2% on each side are often single rows, where a model only guesses.
    places = [round((0.02 + 0.96 * step / (PLACES - 1)) * (len(known) - 1)) for step in range(PLACES)]
    return known.sort().gather(places).unique().sort().to_list()


def value_shown(value: Any, dtype: pl.DataType) -> float | str:
    if dtype.is_numeric():
        return rounded(value)
    if dtype.is_temporal():
        return moment_shown(value, dtype)
    return str(value).lower() if dtype == pl.Boolean else value


def dependence_compute(model: Model, frame: pl.DataFrame, names: list[str]) -> list[Dependence]:
    found, texts = [], {column.name for column in model.columns(frame.schema) if column.kind == "text"}
    for name in names:
        if name in texts:
            # Every text is another one, so a few of them say nothing about the others.
            continue
        column = frame[name]
        values = values_tried(column)
        if len(values) < 2:
            continue
        tried = pl.concat(
            [frame.with_columns(pl.lit(value).cast(column.dtype, strict=False).alias(name)) for value in values]
        )
        outputs = model.outputs(tried).reshape(len(values), frame.height, -1)
        average = {
            label: [rounded(value) for value in outputs[:, :, index].mean(axis=1)]
            for index, label in enumerate(model.outcomes)
        }
        lines = [[rounded(value) for value in line] for line in outputs[:, :LINES, 0].T]
        found.append(
            Dependence(
                feature=name,
                values=[value_shown(value, column.dtype) for value in values],
                average=average,
                lines=lines if len(average) == 1 else [],
            )
        )
    return found
