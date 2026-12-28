"""Boosted trees that stop to grow once more of them do no better on rows that they do not learn from."""

from typing import Any

from datenstrecke.engine.learning.estimators import package_of

LIMIT = 1000
"""How many trees a booster may have when nobody says it."""
TREES = {"lightgbm": "n_estimators", "xgboost": "n_estimators", "catboost": "iterations"}
"""The argument for the number of trees, by package."""
NAMES = {
    **dict.fromkeys(
        ["n_estimators", "iterations", "num_iterations", "num_boost_round", "num_trees", "n_iter"], "trees"
    ),
    "eta": "learning_rate",
}
"""Other names that the packages know for the two arguments that a search for the number of trees gives."""


def limited(path: str, params: dict[str, Any]) -> dict[str, Any]:
    """The arguments of a booster with a limit for its trees, under the names that `trees_best` gives."""
    trees = TREES[package_of(path)]
    named = {NAMES.get(name, name): value for name, value in params.items()}
    limit = named.pop("trees", LIMIT)
    return {**named, trees: limit}


def watching(estimator: Any, table: Any, labels: Any, weights: Any | None, *, patience: int) -> dict[str, Any]:
    """The arguments of `fit` with which a booster stops when so many trees in a row do no better on these rows."""
    package = type(estimator).__module__.split(".")[0]
    if package == "lightgbm":
        from lightgbm import early_stopping

        counts = None if weights is None else [weights]
        stop = early_stopping(patience, verbose=False)
        return {"eval_X": table, "eval_y": labels, "eval_sample_weight": counts, "callbacks": [stop]}
    if package == "xgboost":
        estimator.set_params(early_stopping_rounds=patience)
        counts = None if weights is None else [weights]
        return {"eval_set": [(table, labels)], "sample_weight_eval_set": counts, "verbose": False}
    from catboost import Pool

    pool = Pool(table, labels, cat_features=estimator.get_param("cat_features"), weight=weights)
    return {"eval_set": pool, "early_stopping_rounds": patience}


def trees_best(estimator: Any) -> dict[str, Any]:
    """The number of trees with which a booster did best, as arguments for one that learns from every row."""
    package = type(estimator).__module__.split(".")[0]
    if package == "lightgbm":
        return {"n_estimators": estimator.best_iteration_ or estimator.n_estimators}
    if package == "xgboost":
        return {"n_estimators": estimator.best_iteration + 1}
    # CatBoost derives its rate from the number of trees, so the rate has to stay with them.
    return {"iterations": estimator.best_iteration_ + 1, "learning_rate": estimator.learning_rate_}
