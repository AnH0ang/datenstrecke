"""The algorithms that the form offers and that a `train_auto` transform compares, as data.

The Studio reads this list from the JSON Schema of the field `estimator`, so a new entry shows up there by itself.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

type Task = Literal["classification", "regression"]
type Problem = Task | Literal["clustering", "anomalies", "forecasting"]
"""What a model does. Clusterings and anomalies learn without a target."""
type Name = Literal[
    "linear", "lasso", "decision_tree", "random_forest", "extra_trees", "lightgbm", "xgboost", "catboost", "svm", "knn",
    "neural_net", "baseline",
]  # fmt: skip


@dataclass(frozen=True)
class Algorithm:
    name: Name | None
    """What `algorithms` of a `train_auto` transform calls it. None for one that is only in the form."""
    task: Task
    estimator: str
    """The import path of its class."""
    label: str
    hint: str
    space: dict[str, dict[str, Any]] = field(default_factory=dict)
    """What a search tries when the transform names no space."""
    params: dict[str, Any] = field(default_factory=dict)
    """What a `train_auto` transform starts with."""
    scaled: bool = False
    """Whether it compares columns with each other, so that numbers need the same scale."""
    graded: bool = True
    """Whether it gives probabilities. If not, they are learned from its scores."""
    small: bool = False
    """Whether it takes too long on many rows for a preset."""
    cores: str | None = None
    """The argument that says on how many cores it learns. None for one that uses a single core."""


RATE = {"float": [0.01, 0.3], "log": True}
TREES = {"int": [50, 500]}
SHARE = {"float": [0.5, 1.0]}
LIGHTGBM = {
    "learning_rate": RATE,
    "n_estimators": TREES,
    "num_leaves": {"int": [7, 127], "log": True},
    "min_child_samples": {"int": [5, 100], "log": True},
    "colsample_bytree": SHARE,
}
XGBOOST = {
    "learning_rate": RATE,
    "n_estimators": TREES,
    "max_depth": {"int": [2, 10]},
    "min_child_weight": {"float": [1.0, 20.0], "log": True},
    "subsample": SHARE,
    "colsample_bytree": SHARE,
}
CATBOOST = {
    "learning_rate": RATE,
    "iterations": TREES,
    "depth": {"int": [3, 8]},
    "l2_leaf_reg": {"float": [1.0, 10.0], "log": True},
}
FOREST = {
    "max_depth": {"int": [3, 20]},
    "min_samples_leaf": {"int": [1, 20], "log": True},
    "max_features": {"float": [0.2, 1.0]},
}
TREE = {"max_depth": {"int": [2, 5]}, "min_samples_leaf": {"int": [5, 100], "log": True}}
NEIGHBORS = {"n_neighbors": {"int": [1, 50], "log": True}, "weights": {"choice": ["uniform", "distance"]}}
NETWORK = {
    "hidden_layer_sizes": {"int": [16, 256], "log": True},
    "alpha": {"float": [0.00001, 0.1], "log": True},
    "learning_rate_init": {"float": [0.0001, 0.01], "log": True},
}
MARGIN = {"C": {"float": [0.01, 100.0], "log": True}, "gamma": {"choice": ["scale", "auto"]}}
STRENGTH = {"float": [0.001, 100.0], "log": True}

PATIENT = {"max_iter": 1000}
STOPPING = {"max_iter": 300, "early_stopping": True}

ALGORITHMS = [
    Algorithm(
        "lightgbm", "classification", "lightgbm.LGBMClassifier", "LightGBM", "Boosted trees", LIGHTGBM,
        cores="n_jobs",
    ),
    Algorithm(
        "lightgbm", "regression", "lightgbm.LGBMRegressor", "LightGBM", "Boosted trees", LIGHTGBM,
        cores="n_jobs",
    ),
    Algorithm(
        "xgboost", "classification", "xgboost.XGBClassifier", "XGBoost", "Boosted trees", XGBOOST,
        cores="n_jobs",
    ),
    Algorithm(
        "xgboost", "regression", "xgboost.XGBRegressor", "XGBoost", "Boosted trees", XGBOOST,
        cores="n_jobs",
    ),
    Algorithm(
        "catboost", "classification", "catboost.CatBoostClassifier", "CatBoost", "Boosted trees", CATBOOST,
        cores="thread_count",
    ),
    Algorithm(
        "catboost", "regression", "catboost.CatBoostRegressor", "CatBoost", "Boosted trees", CATBOOST,
        cores="thread_count",
    ),
    Algorithm(
        "random_forest", "classification", "sklearn.ensemble.RandomForestClassifier", "Random forest",
        "The average of deep trees", FOREST, cores="n_jobs",
    ),
    Algorithm(
        "random_forest", "regression", "sklearn.ensemble.RandomForestRegressor", "Random forest",
        "The average of deep trees", FOREST, cores="n_jobs",
    ),
    Algorithm(
        "extra_trees", "classification", "sklearn.ensemble.ExtraTreesClassifier", "Extra trees",
        "A forest with random cuts", FOREST, cores="n_jobs",
    ),
    Algorithm(
        "extra_trees", "regression", "sklearn.ensemble.ExtraTreesRegressor", "Extra trees",
        "A forest with random cuts", FOREST, cores="n_jobs",
    ),
    Algorithm(
        "decision_tree", "classification", "sklearn.tree.DecisionTreeClassifier", "Decision tree",
        "One tree that people can read", TREE, {"max_depth": 4},
    ),
    Algorithm(
        "decision_tree", "regression", "sklearn.tree.DecisionTreeRegressor", "Decision tree",
        "One tree that people can read", TREE, {"max_depth": 4},
    ),
    Algorithm(
        "linear", "classification", "sklearn.linear_model.LogisticRegression", "Logistic regression",
        "One weight per column", {"alpha": STRENGTH}, PATIENT, scaled=True,
    ),
    Algorithm(
        "linear", "regression", "sklearn.linear_model.Ridge", "Ridge regression", "One weight per column",
        {"alpha": STRENGTH}, scaled=True,
    ),
    Algorithm(
        None, "regression", "sklearn.linear_model.LinearRegression", "Linear regression",
        "One weight per column, without a penalty", scaled=True,
    ),
    Algorithm(
        "lasso", "classification", "sklearn.linear_model.LogisticRegression", "Lasso",
        "Weights for the columns that matter", {"alpha": STRENGTH}, {"l1_ratio": 1.0, "solver": "saga", **PATIENT},
        scaled=True,
    ),
    Algorithm(
        "lasso", "regression", "sklearn.linear_model.Lasso", "Lasso", "Weights for the columns that matter",
        {"alpha": {"float": [0.0001, 10.0], "log": True}}, {"alpha": 0.01}, scaled=True,
    ),
    Algorithm(
        "svm", "classification", "sklearn.svm.SVC", "Support vector machine", "Up to some thousand rows", MARGIN,
        scaled=True, graded=False, small=True,
    ),
    Algorithm(
        "svm", "regression", "sklearn.svm.SVR", "Support vector machine", "Up to some thousand rows", MARGIN,
        scaled=True, small=True,
    ),
    Algorithm(
        "knn", "classification", "sklearn.neighbors.KNeighborsClassifier", "Nearest neighbors", "What similar rows had",
        NEIGHBORS, scaled=True, small=True,
    ),
    Algorithm(
        "knn", "regression", "sklearn.neighbors.KNeighborsRegressor", "Nearest neighbors", "What similar rows had",
        NEIGHBORS, scaled=True, small=True,
    ),
    Algorithm(
        "neural_net", "classification", "sklearn.neural_network.MLPClassifier", "Neural network", "One hidden layer",
        NETWORK, STOPPING, scaled=True,
    ),
    Algorithm(
        "neural_net", "regression", "sklearn.neural_network.MLPRegressor", "Neural network", "One hidden layer",
        NETWORK, STOPPING, scaled=True,
    ),
    Algorithm(
        "baseline", "classification", "sklearn.dummy.DummyClassifier", "Baseline", "Ignores the features",
        params={"strategy": "prior"},
    ),
    Algorithm(
        "baseline", "regression", "sklearn.dummy.DummyRegressor", "Baseline", "Ignores the features",
        params={"strategy": "mean"},
    ),
]  # fmt: skip

BY_ESTIMATOR = {item.estimator: item for item in reversed(ALGORITHMS)}
"""Two algorithms can share a class. Then the first one in the list stands for it."""


def algorithms_for(task: Task) -> dict[str, Algorithm]:
    return {item.name: item for item in ALGORITHMS if item.task == task and item.name}


def algorithm_options() -> list[Any]:
    """What the form of a `train_auto` transform offers."""
    return [
        {"value": item.name, "label": item.label, "hint": item.hint, "task": item.task}
        for item in ALGORITHMS
        if item.name
    ]


def estimator_options() -> list[Any]:
    """What the form of a `train` transform offers."""
    return [
        {
            "value": path,
            "label": item.label,
            "hint": f"{item.hint}, {item.task}",
            "task": item.task,
            "params": [*dict.fromkeys([*item.space, *item.params])],
            "space": item.space,
            "scaled": item.scaled,
        }
        for path, item in ((item.estimator, item) for item in ALGORITHMS)
        if BY_ESTIMATOR[path] is item
    ]
