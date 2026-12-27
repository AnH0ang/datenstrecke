"""Which features matter: what the estimator says itself, and what the model loses without each of them."""

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.metrics import LOWER, model_measure
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded

REPEATS = 5


class Loss(BaseModel):
    """What the metric loses when the values of one feature are shuffled between the rows."""

    feature: str
    loss: float
    spread: float
    """The standard deviation between the repeats."""


def importance_compute(model: Model) -> list[tuple[str, float]]:
    """How much each input column of the estimator weighs, as a share."""
    pipeline = hasattr(model.estimator, "steps")
    final = model.estimator[-1] if pipeline else model.estimator
    weights = getattr(final, "feature_importances_", None)
    if weights is None and hasattr(final, "coef_"):
        weights = abs(final.coef_).reshape(-1, final.coef_.shape[-1]).mean(axis=0)
    if weights is None:
        return []
    names = model.features
    if pipeline and len(model.estimator) > 1:
        try:
            names = model.estimator[:-1].get_feature_names_out()
        except AttributeError:
            # A step such as a FunctionTransformer does not say what it makes of the columns.
            return []
    total = float(sum(weights)) or 1.0
    pairs = [(str(name), float(weight) / total) for name, weight in zip(names, weights, strict=True)]
    return sorted(pairs, key=lambda pair: -pair[1])[:20]


def importance_permuted(model: Model, frame: pl.DataFrame, metric: str, threshold: float | None = None) -> list[Loss]:
    """The features in the order of what the model loses without them. It works for every estimator."""
    whole = model_measure(model, frame, threshold)[metric]
    sign, found = -1 if metric in LOWER else 1, []
    for name in model.features:
        shuffled = [frame.with_columns(pl.col(name).shuffle(seed=seed)) for seed in range(REPEATS)]
        losses = pl.Series([sign * (whole - model_measure(model, part, threshold)[metric]) for part in shuffled])
        found.append(Loss(feature=name, loss=rounded(losses.mean()), spread=rounded(losses.std())))
    return sorted(found, key=lambda item: -item.loss)
