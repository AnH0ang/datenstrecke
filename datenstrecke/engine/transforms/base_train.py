import logging
from abc import ABC, abstractmethod
from typing import Any, ClassVar, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.estimators import Task
from datenstrecke.engine.learning.features import RARE, features_choose
from datenstrecke.engine.learning.importance import importance_compute
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.judged import Judged
from datenstrecke.engine.learning.metrics import metric_main, metrics_average, metrics_compute, model_measure
from datenstrecke.engine.learning.model import Model, ModelSpec
from datenstrecke.engine.learning.report import Report, Stage
from datenstrecke.engine.learning.trees import trees_count
from datenstrecke.engine.learning.tuning import Tune
from datenstrecke.engine.learning.validation import Validation
from datenstrecke.engine.learning.warnings import Finding, Subject, warnings_find
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import DATA, Port

MODEL = "model"
VALIDATION = "validation"

type Part = tuple[pl.DataFrame, pl.DataFrame]
"""The rows that a model learns from, and the rows that measure it."""


class BaseTrain(BaseTransform, ABC):
    """Fits a model on the input `data`. A table on the input `validation` measures it.

    A member says how a model is fitted. The columns, the metrics, the search and the versions are the same for all.
    """

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), VALIDATION: Port(required=False)}
    gives: ClassVar[dict[str, Kind]] = {MODEL: "model"}

    target: str = Field(description="The label column")
    features: list[str] = Field(default=[], description="Feature columns. Empty means every column but the target")
    exclude: list[str] = Field(default=[], description="Columns to leave out")
    params: dict[str, Any] = Field(default={}, description="Arguments for the estimator or the function")
    validation: Validation | None = Field(
        default=None, description="How metrics are measured. Without it, a fifth of the rows is held out"
    )
    tune: Tune | None = Field(default=None, description="Hyperparameter search")
    metric: str | None = Field(default=None, description="The metric to optimize and to compare versions by")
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
    def explicit(self) -> bool:
        return self.rebuild != "auto"

    def problems(self) -> list[tuple[str, str]]:
        if self.validation and VALIDATION in self.inputs:
            return [("validation", "The input `validation` already measures the model. Remove one of the two")]
        return []

    @abstractmethod
    def learns(self) -> Task:
        """What kind of model it fits."""

    @abstractmethod
    def settings_check(self, context: Context, label: pl.DataType) -> None:
        """Raise an error when the settings do not go with what fits the model."""

    @abstractmethod
    def fit(self, rows: pl.DataFrame, features: list[str], params: dict[str, Any], context: Context) -> Model:
        """A model that learned from these rows. Each of them has a label."""

    def unused(self, rows: pl.DataFrame, features: list[str]) -> list[str]:
        """The features that this way of fitting can learn nothing from."""
        return []

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        for frame in trial.frames.values():
            features_choose(frame.collect_schema(), self.target, self.features, self.exclude)
        schema = trial.frames[DATA].collect_schema()
        self.settings_check(trial.context, schema[self.target])
        added = {}
        if self.learns() == "regression":
            added = {"prediction": "Float64"}
        elif schema[self.target] == pl.Boolean:
            added = {"prediction": "Boolean", "probability": "Float64"}
        features = features_choose(schema, self.target, self.features, self.exclude)
        return {MODEL: ModelSpec(target=self.target, features=features, added=added)}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        rows = execution.frames[DATA].collect()
        features = features_choose(rows.schema, self.target, self.features, self.exclude)
        rows = rows.filter(pl.col(self.target).is_not_null())
        if rows.is_empty():
            raise StepError(f"No row has a value in {self.target}")
        for name in self.unused(rows, features):
            logging.getLogger("datenstrecke").warning(
                f"The model learns nothing from {name}: each of its values is in fewer than {RARE:.0%} of the rows. "
                "Turn it into categories or numbers in a query transform, or exclude it"
            )
        params, trials = execution.context.resolve(self.params), []
        metric = self.metric or ("roc_auc" if self.learns() == "classification" else "rmse")
        if self.tune:
            learned, _ = self.parts(rows, execution)[0]
            inner = self.divide(learned)
            best, trials = self.tune.search(
                lambda chosen: self.measure(inner, features, {**params, **chosen}, execution.context), metric, self.seed
            )
            params = {**params, **best}
        # The version that is kept learns from every row. Its metrics come from rows it did not see.
        model, parts = self.fit(rows, features, params, execution.context), self.parts(rows, execution)
        tried = [self.fit(rest, features, params, execution.context) for rest, _ in parts]
        judged = [Judged.of(fitted, held) for fitted, (_, held) in zip(tried, parts, strict=True)]
        model.metrics = metrics_average([metrics_compute(found) for found in judged])
        manifest = execution.tracker.model_log(
            name=self.outputs[MODEL], model=model, frame=rows, tags=execution.tags, metric=metric, trials=trials
        )
        report = Report(
            metric=metric_main(model.metrics, metric),
            importance=importance_compute(model),
            trees=trees_count(model),
            learning=self.stages(parts[0], features, params, execution.context) if self.learning_curve else [],
            warnings=self.warnings(tried[0], judged[0], parts[0], rows, metric),
        )
        for found in report.warnings:
            logging.getLogger("datenstrecke").warning(found.message)
        return {MODEL: Outcome(model=manifest, metrics=model.metrics, report=report, sample=sample_take(rows))}

    def stages(self, part: Part, features: list[str], params: dict[str, Any], context: Context) -> list[Stage]:
        """The learning curve: the same model after a tenth, a quarter, a half, three quarters and all of the rows."""
        rest, held = part
        mixed = rest.sample(fraction=1, shuffle=True, seed=self.seed)
        found = []
        for share in (0.1, 0.25, 0.5, 0.75, 1):
            learned = mixed.head(round(share * mixed.height))
            # A class that is missing in a small part would change what the metrics mean.
            if self.learns() == "classification" and learned[self.target].n_unique() < rest[self.target].n_unique():
                continue
            model = self.fit(learned, features, params, context)
            measured = (model_measure(model, learned), model_measure(model, held))
            found.append(Stage(rows=learned.height, learned=measured[0], measured=measured[1]))
        return found

    def warnings(self, model: Model, judged: Judged, part: Part, rows: pl.DataFrame, metric: str) -> list[Finding]:
        """What is worth a second look, seen on a model that knows only the rows of the first side of a part."""
        (rest, held), metrics = part, metrics_compute(judged)
        subject = Subject(
            model=model,
            rows=held,
            judged=judged,
            metric=metric_main(metrics, metric),
            metrics=metrics,
            before=model_measure(model, rest),
            learned=rows,
            weights=dict(importance_compute(model)),
        )
        return warnings_find(subject)

    def parts(self, rows: pl.DataFrame, execution: Execution) -> list[Part]:
        """What gives the metrics of a version."""
        if VALIDATION in execution.frames:
            return [(rows, execution.frames[VALIDATION].filter(pl.col(self.target).is_not_null()).collect())]
        parts = self.divide(rows)
        # The best of many trials is also the luckiest one, so the rows that chose it cannot measure it. With folds,
        # one is kept away from the search, because a search for each of them would take that many times as long.
        return parts[:1] if self.tune else parts

    def divide(self, rows: pl.DataFrame) -> list[Part]:
        """Rows to learn from and rows to measure on, once for a holdout and once per fold."""
        validation = self.validation or Validation(holdout=0.2)
        divided = validation.divide(rows.get_column(self.target), self.learns(), self.seed)
        return [(rows[rest], rows[held]) for rest, held in divided]

    def measure(
        self, parts: list[Part], features: list[str], params: dict[str, Any], context: Context
    ) -> dict[str, float]:
        """The metrics on rows that the model did not learn from."""
        return metrics_average([model_measure(self.fit(rest, features, params, context), held) for rest, held in parts])
