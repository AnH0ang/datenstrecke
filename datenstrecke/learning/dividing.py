"""Ways to divide rows into the ones to learn from and the ones to measure on, as row numbers.

The notebook of a version shows the source of the way that was used, so each function stands on its own.
"""

from typing import Any

import polars as pl


def divide_random(labels: Any, *, holdout: float | None, folds: int | None, classes: bool, seed: int) -> list[Any]:
    """Any rows, with the same share of each class on both sides where that is possible."""
    import numpy as np
    from sklearn.model_selection import KFold, StratifiedKFold, train_test_split

    if folds:
        kind = StratifiedKFold if classes else KFold
        return list(kind(folds, shuffle=True, random_state=seed).split(labels, labels))
    alone = np.unique(labels, return_counts=True)[1].min() == 1
    stratify = labels if classes and not alone else None
    return [train_test_split(range(len(labels)), test_size=holdout, random_state=seed, stratify=stratify)]


def divide_groups(
    keys: Any, labels: Any, *, holdout: float | None, folds: int | None, classes: bool, seed: int
) -> list[Any]:
    """All rows with the same key land on the same side."""
    from sklearn.model_selection import GroupKFold, GroupShuffleSplit, StratifiedGroupKFold

    if folds:
        kind: Any = StratifiedGroupKFold if classes else GroupKFold
        return list(kind(folds, shuffle=True, random_state=seed).split(labels, labels, keys))
    return list(GroupShuffleSplit(1, test_size=holdout, random_state=seed).split(labels, labels, keys))


def divide_time(moments: pl.Series, *, holdout: float | None, folds: int | None) -> list[Any]:
    """Learn from what came before, and measure on what followed. Rows of the same moment stay together."""
    # The share of the rows that are older. A row without a moment counts as the oldest.
    older = ((moments.rank("min") - 1) / len(moments)).fill_null(0)
    if folds:
        block = (older * (folds + 1)).floor()
        return [((block < at).arg_true().to_numpy(), (block == at).arg_true().to_numpy()) for at in range(1, folds + 1)]
    late = older >= 1 - (holdout or 0)
    return [((~late).arg_true().to_numpy(), late.arg_true().to_numpy())]
