from collections.abc import Callable
from typing import Any, Literal

import polars as pl

type Calibration = Literal["sigmoid", "isotonic"]


def calibrated_fit(
    fit: Callable[[pl.DataFrame], Any],
    rows: pl.DataFrame,
    *,
    inputs: Callable[[pl.DataFrame], pl.DataFrame],
    target: str,
    part: tuple[pl.DataFrame, pl.DataFrame],
    method: Calibration,
) -> Any:
    """A classifier whose 30% happens in 30% of the cases.

    How far off its probabilities are is learned from rows that are held out. Then it learns from every row.
    """
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.frozen import FrozenEstimator

    rest, held = part
    model: Any = CalibratedClassifierCV(FrozenEstimator(fit(rest)), method=method)
    model.fit(inputs(held), held[target].to_numpy())
    model.estimator = model.calibrated_classifiers_[0].estimator = FrozenEstimator(fit(rows))
    return model
