import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from functools import partial
from typing import Any, ClassVar

import polars as pl

from datenstrecke.context import Context
from datenstrecke.errand import Answer, Errand
from datenstrecke.errors import DefinitionError, StepError
from datenstrecke.learning.algorithms import Task
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.calibration import Calibration, calibrated_fit
from datenstrecke.learning.contest import Contest, metrics_average
from datenstrecke.learning.features import RARE, features_choose, matrix
from datenstrecke.learning.importance import importance_compute
from datenstrecke.learning.inputs import sample_take
from datenstrecke.learning.interval import Interval
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.metrics import classes_measure, metric_main
from datenstrecke.learning.model import Model
from datenstrecke.learning.recipe import Recipe
from datenstrecke.learning.report import Report, Stage
from datenstrecke.learning.trees import trees_count
from datenstrecke.learning.tuning import Tune
from datenstrecke.learning.validation import Part, Validation
from datenstrecke.learning.warnings import Finding, Subject, warnings_find
from datenstrecke.spec import BaseTyped

MODEL = "model"
VALIDATION = "validation"
DATA = "data"


class BaseTrain(BaseTyped, ABC):
    """Fits a model on the input `data`. A table on the input `validation` measures it.

    A member says what may be fitted and how. The columns, the metrics, the search and the versions are the same for
    all. The engine knows the same settings, with what the form says about them, and has checked them.
    """

    registry: ClassVar[dict[str, Any]] = {}

    target: str
    features: list[str] = []
    """Empty means every column but the target."""
    exclude: list[str] = []
    validation: Validation | None = None
    """Without it, a fifth of the rows is held out."""
    tune: Tune | None = None
    metric: str | None = None
    calibrate: Calibration | None = None
    interval: float | None = None
    learning_curve: bool = False
    seed: int = 0
    outputs: dict[str, str]
    """Output port to the dataset that it writes."""

    @property
    def measuring(self) -> list[str]:
        """The functions of the project that measure the model."""
        return [self.metric] if self.metric and ":" in self.metric else []

    @property
    def rule(self) -> Validation:
        """How rows are held out, wherever that is needed."""
        return self.validation or Validation(holdout=0.2)

    @abstractmethod
    def learns(self) -> Task:
        """What kind of model it fits."""

    @abstractmethod
    def settings_check(self, context: Context) -> None:
        """Raise an error when the settings do not go with what fits the model."""

    @abstractmethod
    def compete(self, contest: Contest, recipe: Recipe, rows: pl.DataFrame) -> None:
        """Enter what may be fitted. The best entry becomes the model."""

    @abstractmethod
    def recipe(self, features: list[str], context: Context) -> Recipe:
        """What is fitted. With something to choose from, the start of every candidate."""

    @abstractmethod
    def estimator_fit(self, recipe: Recipe, context: Context, rows: pl.DataFrame) -> Any:
        """A fitted estimator. Each of the rows has a label."""

    @property
    def competitive(self) -> bool:
        """Whether there is something to choose from."""
        return self.tune is not None

    def unused(self, rows: pl.DataFrame, features: list[str]) -> list[str]:
        """The features that this way of fitting can learn nothing from."""
        return []

    def reserved(self) -> list[str]:
        """Columns with a task of their own. They are features only when `features` names them."""
        return self.rule.columns

    def features_of(self, schema: pl.Schema) -> list[str]:
        reserved = [name for name in self.reserved() if name != self.target and name not in self.exclude]
        exclude = self.exclude if self.features else [*self.exclude, *reserved]
        return features_choose(schema, self.target, self.features, exclude)

    def judge(self, context: Context) -> Judge:
        usual = "roc_auc" if self.learns() == "classification" else "rmse"
        return Judge.load(context.root, self.metric or usual, self.measuring)

    def check(self, errand: Errand) -> Answer:
        """Only what the engine cannot tell: whether the estimator and the functions take the settings.

        It also does not know what an estimator learns that is not in its own list.
        """
        if self.learns() == "regression" and self.calibrate:
            raise DefinitionError("Only a classifier has probabilities to calibrate", field="calibrate")
        if self.learns() == "classification" and self.interval:
            raise DefinitionError("Only a regression has an interval around its predictions", field="interval")
        self.settings_check(errand.context)
        self.judge(errand.context)
        return Answer()

    def run(self, errand: Errand) -> Answer:
        rows, context = errand.frames[DATA].collect(), errand.context
        features = self.features_of(rows.schema)
        rows = rows.filter(pl.col(self.target).is_not_null())
        if rows.is_empty():
            raise StepError(f"No row has a value in {self.target}")
        for name in self.unused(rows, features):
            logging.getLogger("datenstrecke").warning(
                f"The model learns nothing from {name}: each of its values is in fewer than {RARE:.0%} of the rows. "
                "Turn it into categories or numbers in a query transform, or exclude it"
            )
        recipe, judge, fit = self.recipe(features, context), self.judge(context), partial(self.fit, context)
        parts, contest = [], Contest(fit, judge, [], self.seed)
        if self.competitive:
            # The best of many is also the luckiest one, so the rows that chose it cannot measure it. With folds, one
            # is kept away from the search, because a search for each of them would take that many times as long.
            parts = self.parts(rows, errand)[:1]
            contest.parts = self.divide(parts[0][0])
            self.compete(contest, recipe, parts[0][0])
            recipe = contest.winner(recipe)
        # The version that is kept learns from every row. Its metrics come from rows it did not see.
        model = fit(recipe, rows)
        parts = parts or self.parts(rows, errand)
        answers = [Answers.of(fit(recipe, rest), held) for rest, held in parts]
        folds = [judge.measure(one) for one in answers]
        model.metrics = metrics_average(folds)
        if self.interval:
            judged = pl.concat([one.rows.select(self.target, "prediction") for one in answers])
            truth, predicted = judged[self.target].cast(pl.Float64).to_numpy(), judged["prediction"].to_numpy()
            model.interval = Interval.learn(self.interval, truth, predicted)
        manifest = errand.tracker.model_log(
            name=self.outputs[MODEL], model=model, frame=rows, tags=errand.tags, metric=judge.metric,
            minimize=judge.minimize, trials=contest.trials, folds=folds,
        )  # fmt: skip
        report = Report(
            metric=metric_main(model.metrics, judge.metric),
            importance=importance_compute(model),
            classes=classes_measure(answers),
            folds=folds,
            leaderboard=contest.entries,
            trials=contest.trials,
            learning=self.stages(partial(fit, recipe), judge, parts[0]) if self.learning_curve else [],
            trees=trees_count(model),
            warnings=self.warnings(answers[0], judge, parts[0], rows),
        )
        for found in report.warnings:
            logging.getLogger("datenstrecke").warning(found.message)
        value = {
            "model": manifest.model_dump(mode="json"),
            "metrics": model.metrics,
            "report": report.model_dump(mode="json"),
        }
        return Answer(value, {"sample": sample_take(rows).lazy()})

    def stages(self, fit: Callable[[pl.DataFrame], Model], judge: Judge, part: Part) -> list[Stage]:
        """The learning curve: the same model after a tenth, a quarter, a half, three quarters and all of the rows."""
        rest, held = part
        mixed = rest.sample(fraction=1, shuffle=True, seed=self.seed)
        found = []
        for share in (0.1, 0.25, 0.5, 0.75, 1):
            learned = mixed.head(round(share * mixed.height))
            # A class that is missing in a small part would change what the metrics mean.
            if self.learns() == "classification" and learned[self.target].n_unique() < rest[self.target].n_unique():
                continue
            try:
                model = fit(learned)
            except (StepError, ValueError) as error:
                # Some settings divide the rows again, which takes more of them than a small part has.
                logging.getLogger("datenstrecke").warning(
                    "The learning curve leaves out %s rows: %s", learned.height, error
                )
                continue
            measured = [judge.measure(Answers.of(model, some)) for some in (learned, held)]
            found.append(Stage(rows=learned.height, learned=measured[0], measured=measured[1]))
        return found

    def warnings(self, answers: Answers, judge: Judge, part: Part, rows: pl.DataFrame) -> list[Finding]:
        """What is worth a second look, seen on a model that knows only the rows of the first side of a part."""
        (rest, held), metrics = part, judge.measure(answers)
        subject = Subject(
            answers=answers,
            rows=held,
            metric=metric_main(metrics, judge.metric),
            metrics=metrics,
            before=judge.measure(Answers.of(answers.model, rest)),
            learned=rows,
            weights=dict(importance_compute(answers.model)),
        )
        return warnings_find(subject)

    def fit(self, context: Context, recipe: Recipe, rows: pl.DataFrame) -> Model:
        """A model that learned from these rows."""
        fit = partial(self.estimator_fit, recipe, context)
        if recipe.calibrate:
            [part] = recipe.validation.once().divide(rows, self.target, self.learns(), self.seed)
            inputs = partial(matrix, features=recipe.features)
            estimator = calibrated_fit(fit, rows, inputs=inputs, target=self.target, part=part, method=recipe.calibrate)
        else:
            estimator = fit(rows)
        schema = {name: str(rows.schema[name]) for name in recipe.features}
        return Model(
            estimator=estimator, features=recipe.features, target=self.target, params=recipe.params, schema=schema,
            recipe=recipe,
        )  # fmt: skip

    def parts(self, rows: pl.DataFrame, errand: Errand) -> list[Part]:
        """What gives the metrics of a version."""
        if VALIDATION in errand.frames:
            return [(rows, errand.frames[VALIDATION].filter(pl.col(self.target).is_not_null()).collect())]
        return self.divide(rows)

    def divide(self, rows: pl.DataFrame) -> list[Part]:
        """Rows to learn from and rows to measure on, once for a holdout and once per fold."""
        return self.rule.divide(rows, self.target, self.learns(), self.seed)
