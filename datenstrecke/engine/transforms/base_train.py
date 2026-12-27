import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from functools import partial
from typing import Annotated, Any, ClassVar, Self, override

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError, StepError, column_missing, suggest
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import unset
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.learning.algorithms import Task
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.calibration import Calibration, calibrated_fit
from datenstrecke.engine.learning.contest import Contest, metrics_average
from datenstrecke.engine.learning.features import RARE, features_choose, matrix
from datenstrecke.engine.learning.importance import importance_compute
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.interval import Interval
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.metrics import LATER, METRICS, classes_measure, metric_main
from datenstrecke.engine.learning.model import Model, ModelSpec
from datenstrecke.engine.learning.recipe import Recipe
from datenstrecke.engine.learning.report import Report, Stage
from datenstrecke.engine.learning.trees import trees_count
from datenstrecke.engine.learning.tuning import Tune
from datenstrecke.engine.learning.validation import Part, Validation
from datenstrecke.engine.learning.warnings import Finding, Subject, warnings_find
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import DATA, Port

MODEL = "model"
VALIDATION = "validation"
COMPARED = [name for name in METRICS if name not in LATER]
"""The metrics that a version can be chosen by."""


class BaseTrain(BaseTransform, ABC):
    """Fits a model on the input `data`. A table on the input `validation` measures it.

    A member says what may be fitted and how. The columns, the metrics, the search and the versions are the same for
    all.
    """

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), VALIDATION: Port(required=False)}
    gives: ClassVar[dict[str, Kind]] = {MODEL: "model"}

    target: str = Field(description="The label column")
    features: list[str] = Field(default=[], description="Feature columns. Empty means every column but the target")
    exclude: list[str] = Field(default=[], description="Columns to leave out")
    validation: Validation | None = Field(
        default=None, description="How metrics are measured. Without it, a fifth of the rows is held out"
    )
    tune: Tune | None = Field(default=None, description="Tries sets of parameters and keeps the best one")
    metric: str | None = Field(
        default=None,
        description="The metric to optimize and to compare versions by. A function of the project is one, too",
        json_schema_extra={"options": list(COMPARED)},
    )
    calibrate: Calibration | None = Field(
        default=None, exclude_if=unset, description="Corrects probabilities, so that 30% happens in 30% of the cases"
    )
    interval: Annotated[float, Field(gt=0, lt=1)] | None = Field(
        default=None,
        exclude_if=unset,
        description="Adds the range that holds the truth in this share of the cases, such as 0.9",
    )
    learning_curve: bool = Field(
        default=False,
        exclude_if=lambda on: not on,
        description="Also learn from smaller parts of the rows, to see whether more would help",
    )
    seed: int = 0

    @model_validator(mode="after")
    def one_selection(self) -> Self:
        if self.features and self.exclude:
            raise ValueError("Give features or exclude, not both")
        return self

    @property
    @override
    def explicit(self) -> bool:
        return self.rebuild != "auto"

    @property
    def measuring(self) -> list[str]:
        """The functions of the project that measure the model."""
        return [self.metric] if self.metric and ":" in self.metric else []

    @property
    def rule(self) -> Validation:
        """How rows are held out, wherever that is needed."""
        return self.validation or Validation(holdout=0.2)

    @override
    def code_hash(self, files: Mapping[str, str]) -> str:
        hashes = [code_hash(files, reference) for reference in self.measuring]
        return digest("".join(hashes)) if hashes else ""

    @override
    def problems(self) -> list[tuple[str, str]]:
        if self.validation and VALIDATION in self.inputs:
            return [("validation", "The input `validation` already measures the model. Remove one of the two")]
        return []

    @abstractmethod
    def learns(self) -> Task:
        """What kind of model it fits."""

    @abstractmethod
    def settings_check(self, context: Context, schema: pl.Schema, features: list[str]) -> None:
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
        for name in self.rule.columns:
            if name not in schema:
                raise DefinitionError(column_missing(name, schema.names()), field="validation")
        reserved = [name for name in self.reserved() if name != self.target and name not in self.exclude]
        exclude = self.exclude if self.features else [*self.exclude, *reserved]
        return features_choose(schema, self.target, self.features, exclude)

    def judge(self, context: Context) -> Judge:
        usual = "roc_auc" if self.learns() == "classification" else "rmse"
        return Judge.load(context.root, self.metric or usual, self.measuring)

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        schema = trial.frames[DATA].collect_schema()
        features = self.features_of(schema)
        if VALIDATION in trial.frames:
            features_choose(trial.frames[VALIDATION].collect_schema(), self.target, features, [])
        self.settings_check(trial.context, schema, features)
        if self.learns() == "regression" and self.calibrate:
            raise DefinitionError("Only a classifier has probabilities to calibrate", field="calibrate")
        if self.learns() == "classification" and self.interval:
            raise DefinitionError("Only a regression has an interval around its predictions", field="interval")
        if self.metric and not self.measuring and self.metric not in COMPARED:
            message = f"There is no metric {self.metric}{suggest(self.metric, COMPARED)}"
            raise DefinitionError(message, field="metric")
        self.judge(trial.context)
        added = {}
        if self.learns() == "regression":
            ends = ["prediction_low", "prediction_high"] if self.interval else []
            added = dict.fromkeys(["prediction", *ends], "Float64")
        elif schema[self.target] == pl.Boolean:
            added = {"prediction": "Boolean", "probability": "Float64"}
        return {MODEL: ModelSpec(target=self.target, features=features, added=added)}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        rows, context = execution.frames[DATA].collect(), execution.context
        features = self.features_of(rows.schema)
        rows = rows.filter(pl.col(self.target).is_not_null())
        if rows.is_empty():
            raise StepError(f"No row has a value in {self.target}")
        for name in self.unused(rows, features):
            logging.getLogger("datenstrecke").warning(
                "The model learns nothing from %s: each of its values is in fewer than %s of the rows. "
                "Turn it into categories or numbers in a query transform, or exclude it",
                name,
                f"{RARE:.0%}",
            )
        recipe, judge, fit = self.recipe(features, context), self.judge(context), partial(self.fit, context)
        parts, contest = [], Contest(fit, judge, [], self.seed)
        if self.competitive:
            # The best of many is also the luckiest one, so the rows that chose it cannot measure it. With folds, one
            # is kept away from the search, because a search for each of them would take that many times as long.
            parts = self.parts(rows, execution)[:1]
            contest.parts = self.divide(parts[0][0])
            self.compete(contest, recipe, parts[0][0])
            recipe = contest.winner(recipe)
        # The version that is kept learns from every row. Its metrics come from rows it did not see.
        model = fit(recipe, rows)
        parts = parts or self.parts(rows, execution)
        answers = [Answers.of(fit(recipe, rest), held) for rest, held in parts]
        folds = [judge.measure(one) for one in answers]
        model.metrics = metrics_average(folds)
        if self.interval:
            judged = pl.concat([one.rows.select(self.target, "prediction") for one in answers])
            truth, predicted = judged[self.target].cast(pl.Float64).to_numpy(), judged["prediction"].to_numpy()
            model.interval = Interval.learn(self.interval, truth, predicted)
        manifest = execution.tracker.model_log(
            name=self.outputs[MODEL], model=model, frame=rows, tags=execution.tags, metric=judge.metric,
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
        return {MODEL: Outcome(model=manifest, metrics=model.metrics, report=report, sample=sample_take(rows))}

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

    def parts(self, rows: pl.DataFrame, execution: Execution) -> list[Part]:
        """What gives the metrics of a version."""
        if VALIDATION in execution.frames:
            return [(rows, execution.frames[VALIDATION].filter(pl.col(self.target).is_not_null()).collect())]
        return self.divide(rows)

    def divide(self, rows: pl.DataFrame) -> list[Part]:
        """Rows to learn from and rows to measure on, once for a holdout and once per fold."""
        return self.rule.divide(rows, self.target, self.learns(), self.seed)
