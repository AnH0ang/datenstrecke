"""The algorithms that a `train_forecast` transform can compare, as data."""

from dataclasses import dataclass
from importlib.util import find_spec
from typing import Any, Literal

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.algorithms import Algorithm, algorithms_for
from datenstrecke.engine.learning.estimators import BOOSTERS, estimator_defaults, package_of
from datenstrecke.engine.learning.recipe import Member

type ForecasterName = Literal[
    "naive", "seasonal_naive", "croston", "ets", "arima", "theta", "linear", "random_forest", "extra_trees",
    "lightgbm", "xgboost", "catboost", "neural_net",
]  # fmt: skip

SINGLE = "datenstrecke.engine.learning.forecasting.single"
FEW = 100
"""Up to this many series, a preset also tries the algorithms that look at each series alone and take long for it."""
BASELINES: list[ForecasterName] = ["naive", "seasonal_naive"]
"""What a model has to beat. They are measured with every other algorithm."""


@dataclass(frozen=True)
class Forecaster:
    name: ForecasterName
    label: str
    hint: str
    slow: bool = False
    """Whether it fits a model of its own for each series, with the package statsmodels."""
    algorithm: Algorithm | None = None
    """What learns from all series together. None for one that goes on with each series alone."""

    @property
    def package(self) -> str:
        return package_of(self.algorithm.estimator) if self.algorithm else "statsmodels" if self.slow else ""

    @property
    def there(self) -> bool:
        return not self.package or find_spec(self.package) is not None

    def member(self, seed: int) -> Member:
        if self.algorithm is None:
            return Member(name=self.name, estimator=f"{SINGLE}:{self.name}")
        # For each boosted tree the cores wait for each other, so that more than two take longer than two.
        cores = {self.algorithm.cores: 2 if self.package in BOOSTERS else -1} if self.algorithm.cores else {}
        fixed = {**estimator_defaults(self.algorithm.estimator, seed), **cores}
        params = {**self.algorithm.params, **CAREFUL.get(self.name, {})}
        return Member(name=self.name, estimator=self.algorithm.estimator, params=params, fixed=fixed)


CAREFUL: dict[str, dict[str, Any]] = {
    # Examples of neighbouring steps are nearly the same, so trees need many of them in a leaf.
    "lightgbm": {"n_estimators": 200, "learning_rate": 0.05, "min_child_samples": 40},
    "xgboost": {"n_estimators": 200, "learning_rate": 0.05, "max_depth": 5, "min_child_weight": 20},
    "catboost": {"iterations": 300, "depth": 6},
    "random_forest": {"min_samples_leaf": 10, "max_features": 0.5, "max_samples": 0.3},
    "extra_trees": {"min_samples_leaf": 10, "max_features": 0.5},
    "linear": {"alpha": 10.0},
}
"""What the algorithms start with here."""

TOGETHER: dict[ForecasterName, str] = {
    "linear": "One weight per column, learned from all series",
    "random_forest": "The average of deep trees, learned from all series",
    "extra_trees": "A forest with random cuts, learned from all series",
    "lightgbm": "Boosted trees, learned from all series",
    "xgboost": "Boosted trees, learned from all series",
    "catboost": "Boosted trees, learned from all series",
    "neural_net": "One hidden layer, learned from all series",
}
"""What learns from all series at once: usual algorithms for a number, on what was known before each step."""

REGRESSIONS = algorithms_for("regression")

FORECASTERS: dict[ForecasterName, Forecaster] = {
    item.name: item
    for item in [
        Forecaster("naive", "Last value", "Repeats the last value"),
        Forecaster("seasonal_naive", "Last season", "Repeats the last week, day or year"),
        Forecaster("croston", "Croston", "For series that are mostly zero, such as spare parts"),
        Forecaster("ets", "Exponential smoothing", "Level and trend of each series, after its season (ETS)", slow=True),
        Forecaster("arima", "ARIMA", "What follows from the last values and errors, after the season", slow=True),
        Forecaster("theta", "Theta", "Halfway between the trend and the last values", slow=True),
        *(
            Forecaster(name, REGRESSIONS[name].label, hint, algorithm=REGRESSIONS[name])
            for name, hint in TOGETHER.items()
        ),
    ]
}


def forecaster_options() -> list[Any]:
    """What the form offers."""
    return [
        {"value": item.name, "label": item.label, "hint": item.hint, "together": item.algorithm is not None}
        for item in FORECASTERS.values()
    ]


def forecasters_check(names: list[ForecasterName]) -> None:
    """Raise an error when the project lacks a package."""
    for name in names:
        found = FORECASTERS[name]
        if not found.there:
            package = found.package
            message = f"{found.label} needs the package {package}. Add it with `uv add {package}`"
            raise DefinitionError(message, field="algorithms")
