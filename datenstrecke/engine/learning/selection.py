from typing import Any


def columns_choose(table: Any, labels: Any, *, best: int | None, classes: bool, seed: int) -> Any:
    """Keeps the best columns of a prepared table, or without a number the ones that say more than chance.

    Five forests see each column beside a shuffled copy, which says nothing about the labels any more. A column says
    more than chance when it weighs more than 95% of all these copies.
    """
    import numpy as np
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import ExtraTreesClassifier, ExtraTreesRegressor

    random = np.random.default_rng(seed)
    # More rows make it slower and hardly change the order.
    some = random.permutation(len(labels))[:10_000]
    rows, truth = np.nan_to_num(np.asarray(table[some], dtype=float), nan=-1), labels[some]
    found = []
    for turn in range(5):
        both = np.hstack([rows, random.permuted(rows, axis=0)])
        kind = ExtraTreesClassifier if classes else ExtraTreesRegressor
        forest = kind(50, min_samples_leaf=5, max_features=0.3, random_state=seed + turn).fit(both, truth)
        found.append(np.split(forest.feature_importances_, 2))
    weights, shuffled = np.mean([own for own, _ in found], axis=0), np.concatenate([copy for _, copy in found])
    ranked = np.argsort(-weights, kind="stable")
    kept = ranked[:best] if best else np.flatnonzero(weights > np.quantile(shuffled, 0.95))
    # A model needs something to learn from, also when nothing says more than chance.
    kept = np.sort(kept if len(kept) else ranked[:1])
    chooser = ColumnTransformer([("chosen", "passthrough", kept.tolist())], verbose_feature_names_out=False)
    return chooser.fit(table)
