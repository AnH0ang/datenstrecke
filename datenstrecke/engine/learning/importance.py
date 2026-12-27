"""Which features matter: what the estimator says itself, and what the model loses without each of them."""

from collections import Counter
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.ensemble import members_of
from datenstrecke.engine.learning.judge import Judge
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
    """How much the twenty heaviest input columns weigh, as a share. An ensemble has the average of its members."""
    found = [weights for member in members_of(model.estimator) if (weights := weights_of(member, model.features))]
    total = Counter()
    for weights in found:
        total.update(weights)
    pairs = [(name, float(weight) / len(found)) for name, weight in total.items()]
    return sorted(pairs, key=lambda pair: -pair[1])[:20]


def weights_of(estimator: Any, names: list[str]) -> dict[str, float]:
    """The shares sum to one. Empty for an estimator that does not say."""
    pipeline = hasattr(estimator, "steps")
    final = estimator[-1] if pipeline else estimator
    weights = getattr(final, "feature_importances_", None)
    if weights is None and hasattr(final, "coef_"):
        weights = abs(final.coef_).reshape(-1, final.coef_.shape[-1]).mean(axis=0)
    if weights is None:
        return {}
    if pipeline and len(estimator) > 1:
        try:
            names = [str(name) for name in estimator[:-1].get_feature_names_out()]
        except AttributeError:
            # A step such as a FunctionTransformer does not say what it makes of the columns.
            return {}
    total = float(sum(weights)) or 1.0
    return {name: float(weight) / total for name, weight in zip(names, weights, strict=True)}


def importance_permuted(model: Model, frame: pl.DataFrame, judge: Judge, threshold: float | None = None) -> list[Loss]:
    """The features in the order of what the metric loses without them. It works for every estimator."""

    def rank(rows: pl.DataFrame) -> float:
        return judge.rank(judge.measure(Answers.of(model, rows, threshold)))

    whole, found = rank(frame), []
    for name in model.features:
        shuffled = [frame.with_columns(pl.col(name).shuffle(seed=seed)) for seed in range(REPEATS)]
        losses = pl.Series([rank(rows) - whole for rows in shuffled])
        found.append(Loss(feature=name, loss=rounded(losses.mean()), spread=rounded(losses.std())))
    return sorted(found, key=lambda item: -item.loss)
