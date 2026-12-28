"""Why a row got its prediction, as a column beside it."""

from typing import Any

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.moments import shown
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.learning.shapley import ORDERS, contributions

REASONS = pl.List(pl.Struct({"feature": pl.String, "value": pl.String, "effect": pl.Float64}))
"""The strongest reason first. The effect is what the feature adds to the probability or to the predicted value."""

BATCH = 5_000


def reasons_give(model: Model, frame: pl.DataFrame, count: int, orders: int = ORDERS) -> pl.Series:
    """The features that moved the prediction of each row the most."""
    if model.sample is None:
        raise StepError("This version was trained before reasons could be given. Train the model again")
    if frame.is_empty():
        return pl.Series("reasons", [], dtype=REASONS)
    found: list[list[dict[str, Any]]] = []
    for part in frame.iter_slices(BATCH):
        found += reasons_batch(model, part, model.sample, count, orders)
    return pl.Series("reasons", found, dtype=REASONS)


def reasons_batch(
    model: Model, frame: pl.DataFrame, sample: pl.DataFrame, count: int, orders: int
) -> list[list[dict[str, Any]]]:
    import numpy

    names, rows = model.features, model.matrix(frame)
    _, shares = contributions(model.outputs, rows, model.matrix(sample), orders)
    # With several classes, the reasons are those for the class that is predicted.
    chosen = numpy.argmax(model.outputs(rows), axis=1)
    effects = shares[numpy.arange(rows.height), :, chosen]
    ranked = numpy.argsort(-abs(effects), axis=1, kind="stable")[:, :count]
    texts = frame.select(shown(name, frame.schema[name]) for name in names)
    return [
        [
            {"feature": names[place], "value": texts.item(row, int(place)), "effect": rounded(effects[row, place])}
            for place in places
        ]
        for row, places in enumerate(ranked)
    ]
