import logging
from abc import ABC, abstractmethod
from typing import Any, ClassVar, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError, StepError, suggest
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.columns import Preparation, preparations_check
from datenstrecke.engine.learning.estimators import estimator_class, estimator_defaults
from datenstrecke.engine.learning.features import features_choose
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.model import Model, ModelSpec
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.report import Report
from datenstrecke.engine.learning.warnings import Finding, Subject
from datenstrecke.engine.learning.warnings.free_text import FreeText
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.base_train import MODEL
from datenstrecke.engine.transforms.ports import DATA, Port

LABELED = ("target", "native")
"""The encodings that need a target or boosted trees."""


class BaseTrainUnlabeled(BaseTransform, ABC):
    """Fits a model that learns without a target. Its versions, its notebook and its predictions are like any others."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port()}
    gives: ClassVar[dict[str, Kind]] = {MODEL: "model"}
    settled: ClassVar[dict[str, str]] = {"random_state": "seed"}
    """The arguments of the estimator that another field sets."""

    features: list[str] = Field(default=[], description="Feature columns. Empty means every column")
    exclude: list[str] = Field(default=[], description="Columns to leave out, such as ids")
    prepare: dict[str, Preparation] = Field(
        default={},
        description="How single features become numbers. A feature that is not named here is prepared by its type",
    )
    params: dict[str, Any] = Field(default={}, description="Arguments for the algorithm")
    seed: int = 0

    @model_validator(mode="after")
    def one_selection(self) -> Self:
        if self.features and self.exclude:
            raise ValueError("Give features or exclude, not both")
        return self

    @property
    def explicit(self) -> bool:
        return self.rebuild != "auto"

    @property
    @abstractmethod
    def estimator(self) -> str:
        """The import path of what is fitted."""

    @property
    def fixed(self) -> dict[str, Any]:
        """Arguments that are better than the usual ones of the estimator."""
        return {}

    @property
    @abstractmethod
    def added(self) -> dict[str, str]:
        """The columns that a prediction adds, with their types."""

    @abstractmethod
    def learn(self, execution: Execution, recipe: Recipe, rows: pl.DataFrame) -> Outcome:
        """Fit the model, log it and describe what it found."""

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        schema = trial.frames[DATA].collect_schema()
        features = features_choose(schema, None, self.features, self.exclude)
        preparations_check(self.prepare, schema, features)
        for name, way in self.prepare.items():
            if way.encode in LABELED:
                message = f"The encoding {way.encode} needs a model with a target. Leave it out, or use frequency"
                raise DefinitionError(message, field=f"prepare.{name}.encode")
        known = [name for name in estimator_class(self.estimator)().get_params() if name not in self.settled]
        for name in self.params:
            if name in self.settled:
                raise DefinitionError(f"{name} is set by the field `{self.settled[name]}`", field=f"params.{name}")
            if name not in known:
                message = f"{self.estimator.split('.')[-1]} has no parameter {name}{suggest(name, known)}"
                raise DefinitionError(message, field=f"params.{name}")
        return {MODEL: ModelSpec(target="", features=features, added=self.added)}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        rows = execution.frames[DATA].collect()
        if rows.is_empty():
            raise StepError("There are no rows to learn from")
        member = Member(
            name=self.estimator.split(".")[-1],
            estimator=self.estimator,
            params=execution.context.resolve(self.params),
            fixed={**estimator_defaults(self.estimator, self.seed), **self.fixed},
        )
        features = features_choose(rows.schema, None, self.features, self.exclude)
        recipe = Recipe(target="", features=features, members=[member], prepare=self.prepare, seed=self.seed)
        return {MODEL: self.learn(execution, recipe, rows)}

    def outcome(self, execution: Execution, model: Model, rows: pl.DataFrame, report: Report) -> Outcome:
        """Log a fitted model as a new version."""
        # The other warnings compare predictions with a target.
        lost = FreeText().find(Subject(Answers(model, rows), rows, report.metric, model.metrics, learned=rows))
        if lost:
            report.warnings.append(Finding(code=FreeText.code, message=lost))
        for found in report.warnings:
            logging.getLogger("datenstrecke").warning(found.message)
        manifest = execution.tracker.model_log(
            name=self.outputs[MODEL], model=model, frame=rows, tags=execution.tags, metric=report.metric,
            trials=report.trials,
        )  # fmt: skip
        report.rows = rows.height
        return Outcome(model=manifest, metrics=model.metrics, report=report, sample=sample_take(rows))
