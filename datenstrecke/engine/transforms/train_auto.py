import logging
import time
from dataclasses import asdict, dataclass
from importlib.util import find_spec
from typing import Any, Literal, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.algorithms import Algorithm, Name, Task, algorithm_options, algorithms_for
from datenstrecke.engine.learning.contest import Contest
from datenstrecke.engine.learning.estimators import BOOSTERS, estimator_defaults, package_of, weights_taken
from datenstrecke.engine.learning.monotonic import monotonic_argument
from datenstrecke.engine.learning.recipe import Ensemble, Member, Recipe
from datenstrecke.engine.learning.tuning import space_parse
from datenstrecke.engine.transforms.base_train_estimator import BaseTrainEstimator

SMALL = 10_000
"""Up to this many rows, a preset also tries the algorithms that take long on many rows."""


@dataclass(frozen=True)
class Preset:
    label: str
    hint: str
    algorithms: list[Name]
    trials: int = 0
    ensemble: Ensemble | None = None


PRESETS = {
    "quick": Preset(
        "Quick", "Three algorithms as they are. A first answer in seconds", ["linear", "random_forest", "lightgbm"]
    ),
    "interpretable": Preset(
        "Interpretable",
        "Only models that people can read, with a search for good parameters",
        ["linear", "lasso", "decision_tree"],
        trials=20,
    ),
    "best": Preset(
        "Best",
        "Every algorithm with a search, and the best three together. This can take hours",
        [
            "lightgbm", "xgboost", "catboost", "random_forest", "extra_trees", "linear", "lasso", "neural_net", "svm",
            "knn",
        ],
        trials=20,
        ensemble="stack",
    ),
}  # fmt: skip


def preset_options() -> list[Any]:
    """What the form offers."""
    return [{"value": name, **asdict(preset)} for name, preset in PRESETS.items()]


class TrainAuto(BaseTrainEstimator):
    """Compares several algorithms on the same rows, and fits the best one."""

    type: Literal["train_auto"] = "train_auto"
    task: Task = Field(default="classification", description="What the model learns. It decides which algorithms fit")
    preset: Literal["quick", "interpretable", "best"] = Field(
        default="quick",
        description="What is compared, how long it is searched, and whether the best compete together",
        json_schema_extra=lambda schema: schema.update(options=preset_options()),
    )
    algorithms: list[Name] = Field(
        default=[],
        description="Compare these instead of the ones of the preset",
        json_schema_extra=lambda schema: schema.update(options=algorithm_options()),
    )
    ensemble: Literal["none", "blend", "stack"] | None = Field(
        default=None,
        description="Whether the best three also compete together: as their average (blend), or with a small model on "
        "top (stack). Empty follows the preset",
    )

    def learns(self) -> Task:
        return self.task

    @property
    @override
    def competitive(self) -> bool:
        return True

    @property
    def together(self) -> Ensemble | None:
        chosen = self.ensemble or PRESETS[self.preset].ensemble
        return None if chosen == "none" else chosen

    @override
    def problems(self) -> list[tuple[str, str]]:
        spaced = self.tune is not None and bool(self.tune.space)
        message = "Each algorithm has a space of its own here. Use a train transform to search in another one"
        return [*super().problems(), *([("tune.space", message)] if spaced else [])]

    def fits(self, algorithm: Algorithm) -> bool:
        """Whether a preset can use an algorithm in this project and with these settings."""
        weighed = self.weight or self.balance == "weights"
        return (
            find_spec(package_of(algorithm.estimator)) is not None
            and (not weighed or weights_taken(algorithm.estimator))
            and (not self.monotonic or monotonic_argument(algorithm.estimator) is not None)
        )

    def chosen(self) -> list[Algorithm]:
        known = algorithms_for(self.task)
        if self.algorithms:
            return [known[name] for name in self.algorithms]
        return [known[name] for name in PRESETS[self.preset].algorithms if self.fits(known[name])]

    @override
    def settings_check(self, context: Context, schema: pl.Schema, features: list[str]) -> None:
        super().settings_check(context, schema, features)
        label = schema[self.target]
        if label.is_float() if self.task == "classification" else not label.is_numeric():
            other = "regression" if self.task == "classification" else "classification"
            message = f"{self.target} is {label}. Set `task: {other}`, or change the type of the column"
            raise DefinitionError(message, field="task")
        if not self.chosen():
            raise DefinitionError("No algorithm of the preset can do this. Name some in `algorithms`", field="preset")
        try:
            members = [self.member(algorithm) for algorithm in self.chosen()]
        except DefinitionError as error:
            raise DefinitionError(error.message, field="algorithms") from error
        self.members_check(members)

    def member(self, algorithm: Algorithm, rows: int = 0) -> Member:
        # For each boosted tree, the cores wait for each other. With few rows that takes longer than the work itself.
        alone = rows <= SMALL and package_of(algorithm.estimator) in BOOSTERS
        cores = {algorithm.cores: 1 if alone else -1} if algorithm.cores else {}
        fixed = {**estimator_defaults(algorithm.estimator, self.seed), **cores}
        return Member(name=str(algorithm.name), estimator=algorithm.estimator, params=algorithm.params, fixed=fixed)

    def recipe(self, features: list[str], context: Context) -> Recipe:
        return self.recipe_of([self.member(self.chosen()[0])], features)

    def compete(self, contest: Contest, recipe: Recipe, rows: pl.DataFrame) -> None:
        found = [item for item in self.chosen() if self.algorithms or not item.small or rows.height <= SMALL]
        trials = self.tune.trials if self.tune else PRESETS[self.preset].trials
        ends = time.monotonic() + self.tune.seconds if self.tune and self.tune.seconds else None
        for place, algorithm in enumerate(found):
            # What one algorithm leaves of its time goes to the ones after it.
            seconds = max(ends - time.monotonic(), 1) / (len(found) - place) if ends else None
            candidate = recipe.model_copy(update={"members": [self.member(algorithm, rows.height)]})
            self.enter(contest, candidate, space_parse(algorithm.space), trials, seconds)
        if not contest.entries:
            raise StepError("No algorithm could learn from these rows. The log says why")
        best = [entry.members[0] for entry in contest.entries if entry.name != "baseline"][:3]
        if self.together and len(best) > 1:
            self.enter(contest, recipe.model_copy(update={"members": best, "ensemble": self.together}), {}, 0, None)

    def enter(self, contest: Contest, recipe: Recipe, *search: Any) -> None:
        """One algorithm that fails must not cost the work of the others."""
        try:
            contest.enter(recipe, *search, plain=True)
        except DefinitionError:
            raise
        except Exception as error:  # noqa: BLE001
            logging.getLogger("datenstrecke").warning("%s is left out: %s", recipe.name, error)
