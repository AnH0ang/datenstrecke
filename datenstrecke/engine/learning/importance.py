"""How much each input column weighs in a model, as a share."""

from collections import Counter
from typing import Any

from datenstrecke.engine.learning.model import Model


def importance_compute(model: Model) -> list[tuple[str, float]]:
    """The twenty heaviest columns."""
    pairs = weights_of(model.estimator, model.features)
    return sorted(((name, float(weight)) for name, weight in pairs.items()), key=lambda pair: -pair[1])[:20]


def weights_of(estimator: Any, names: list[str]) -> dict[str, float]:
    """The shares sum to one. Empty for an estimator that does not say. An ensemble has the average of its members."""
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import StackingClassifier, StackingRegressor, VotingClassifier, VotingRegressor
    from sklearn.frozen import FrozenEstimator

    if isinstance(estimator, FrozenEstimator):
        return weights_of(estimator.estimator, names)
    if isinstance(estimator, CalibratedClassifierCV):
        return weights_of(estimator.calibrated_classifiers_[0].estimator, names)
    if isinstance(estimator, StackingClassifier | StackingRegressor | VotingClassifier | VotingRegressor):
        found = [weights for member in estimator.estimators_ if (weights := weights_of(member, names))]
        total = Counter()
        for weights in found:
            total.update(weights)
        return {name: weight / len(found) for name, weight in total.items()}
    pipeline = hasattr(estimator, "steps")
    final = estimator[-1] if pipeline else estimator
    weights = getattr(final, "feature_importances_", None)
    if weights is None and hasattr(final, "coef_"):
        weights = abs(final.coef_).reshape(-1, final.coef_.shape[-1]).mean(axis=0)
    if weights is None:
        return {}
    if pipeline and len(estimator) > 1:
        try:
            names = estimator[:-1].get_feature_names_out()
        except AttributeError:
            # A step such as a FunctionTransformer does not say what it makes of the columns.
            return {}
    total = float(sum(weights)) or 1.0
    return {name: float(weight) / total for name, weight in zip(names, weights, strict=True)}
