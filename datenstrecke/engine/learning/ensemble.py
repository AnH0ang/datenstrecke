"""Models that are made of several others. Each member is fitted by a function that takes rows."""

from collections.abc import Callable
from typing import Any

import polars as pl


def members_of(estimator: Any) -> list[Any]:
    """The estimators that do the work: the members of an ensemble, without what freezes or calibrates them."""
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import StackingClassifier, StackingRegressor, VotingClassifier, VotingRegressor
    from sklearn.frozen import FrozenEstimator

    if isinstance(estimator, FrozenEstimator):
        return members_of(estimator.estimator)
    if isinstance(estimator, CalibratedClassifierCV):
        return members_of(estimator.calibrated_classifiers_[0].estimator)
    if isinstance(estimator, StackingClassifier | StackingRegressor | VotingClassifier | VotingRegressor):
        return [found for member in estimator.estimators_ for found in members_of(member)]
    return [estimator]


def blend_fit(
    fits: dict[str, Callable[[pl.DataFrame], Any]],
    rows: pl.DataFrame,
    *,
    inputs: Callable[[pl.DataFrame], pl.DataFrame],
    target: str,
) -> Any:
    """The average of what the members say."""
    from sklearn.base import is_classifier
    from sklearn.ensemble import VotingClassifier, VotingRegressor
    from sklearn.frozen import FrozenEstimator

    members: list[Any] = [(name, FrozenEstimator(fit(rows))) for name, fit in fits.items()]
    blend = VotingClassifier(members, voting="soft") if is_classifier(members[0][1]) else VotingRegressor(members)
    return blend.fit(inputs(rows), rows[target].to_numpy())


def stack_fit(
    fits: dict[str, Callable[[pl.DataFrame], Any]],
    rows: pl.DataFrame,
    *,
    inputs: Callable[[pl.DataFrame], pl.DataFrame],
    target: str,
    parts: list[tuple[pl.DataFrame, pl.DataFrame]],
) -> Any:
    """A small model on top learns how far to trust each member, from rows that the member did not learn from."""
    import numpy as np
    from sklearn.base import is_classifier
    from sklearn.ensemble import StackingClassifier, StackingRegressor
    from sklearn.frozen import FrozenEstimator
    from sklearn.linear_model import LogisticRegression, RidgeCV

    def opinions(models: list[Any], table: pl.DataFrame) -> Any:
        if not is_classifier(models[0]):
            return np.column_stack([model.predict(table) for model in models])
        found = [model.predict_proba(table) for model in models]
        # The probabilities of two classes say the same twice.
        return np.hstack([one[:, 1:] if one.shape[1] == 2 else one for one in found])

    said = np.vstack([opinions([fit(rest) for fit in fits.values()], inputs(held)) for rest, held in parts])
    truth = np.concatenate([held[target].to_numpy() for _, held in parts])
    members: list[Any] = [(name, FrozenEstimator(fit(rows))) for name, fit in fits.items()]
    if is_classifier(members[0][1]):
        top = LogisticRegression().fit(said, np.unique(truth, return_inverse=True)[1])
        stack = StackingClassifier(members, FrozenEstimator(top), cv="prefit")
    else:
        stack = StackingRegressor(members, FrozenEstimator(RidgeCV().fit(said, truth)), cv="prefit")
    return stack.fit(inputs(rows), rows[target].to_numpy())
