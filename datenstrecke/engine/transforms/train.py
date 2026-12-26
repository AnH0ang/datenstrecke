from typing import Annotated, Any, ClassVar, Literal

import polars as pl
from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.data import Kind
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.family import Strict
from datenstrecke.engine.learning import (
    LOWER_IS_BETTER,
    MAIN_METRIC,
    estimator_build,
    features_choose,
    importance_compute,
    matrix,
    metrics_compute,
    model_fit,
    model_measure,
    task_of,
)
from datenstrecke.engine.tracking import Trial
from datenstrecke.engine.transforms.base import DATA, EagerTransform, Execution, Outcome, Port, Report

MODEL = "model"
VALIDATION = "validation"


class Validation(Strict):
    """How the metrics of a version are measured, when no dataset is wired to the input `validation`."""

    holdout: Annotated[float, Field(gt=0, lt=1)] | None = None
    folds: Annotated[int, Field(ge=2, le=20)] | None = None

    @model_validator(mode="after")
    def one_way(self) -> "Validation":
        if (self.holdout is None) == (self.folds is None):
            raise ValueError("Give one of holdout or folds")
        return self


class Space(Strict):
    """The values that one parameter may take in a search."""

    whole: tuple[int, int] | None = Field(default=None, alias="int")
    real: tuple[float, float] | None = Field(default=None, alias="float")
    choice: list[Any] | None = None
    log: bool = False

    @model_validator(mode="after")
    def one_kind(self) -> "Space":
        if sum(value is not None for value in (self.whole, self.real, self.choice)) != 1:
            raise ValueError("Give one of int, float or choice")
        return self


class Tune(Strict):
    trials: PositiveInt = 20
    timeout: Duration | None = None
    space: Annotated[dict[str, Space], Field(min_length=1)]


class Train(EagerTransform):
    """Fits a model on the input `data`. A dataset on the input `validation` measures it."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port(), VALIDATION: Port(required=False)}
    gives: ClassVar[dict[str, Kind]] = {MODEL: "model"}

    type: Literal["train"] = "train"
    target: str = Field(description="The label column")
    estimator: str = Field(description="Import path of a scikit-learn compatible class")
    features: list[str] = Field(default=[], description="Feature columns. Empty means every column but the target")
    exclude: list[str] = Field(default=[], description="Columns to leave out")
    params: dict[str, Any] = Field(default={}, description="Arguments for the class")
    validation: Validation | None = Field(
        default=None, description="How metrics are measured. Without it, a fifth of the rows is held out"
    )
    tune: Tune | None = Field(default=None, description="Hyperparameter search")
    metric: str | None = Field(default=None, description="The metric to optimize and to compare versions by")
    seed: int = 0

    @model_validator(mode="after")
    def one_selection(self) -> "Train":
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

    @property
    def measured(self) -> Validation:
        return self.validation or Validation(holdout=0.2)

    def main_metric(self, task: str) -> str:
        return self.metric or MAIN_METRIC[task]

    def run(self, execution: Execution) -> Outcome:
        frame = execution.frames[DATA].collect()
        features = features_choose(frame.schema, self.target, self.features, self.exclude)
        frame = frame.filter(pl.col(self.target).is_not_null())
        if frame.is_empty():
            raise StepError(f"No row has a value in {self.target}")
        params = execution.context.resolve(self.params)
        trials: list[Trial] = []
        if self.tune:
            params, trials = self.search(frame, features, params, execution)
        metrics = self.measure(frame, features, params, execution)
        # The version that is kept learns from every row. Its metrics come from rows it did not see.
        model = model_fit(estimator_build(self.estimator, params, self.seed), frame, self.target, features, params)
        model.metrics = metrics
        manifest = execution.tracker.model_log(
            name=execution.outputs[MODEL],
            model=model,
            frame=frame,
            trained_on=execution.tags.get("datenstrecke.input", ""),
            tags=execution.tags,
            trials=trials,
        )
        manifest.metric = self.main_metric(model.task)
        manifest.lock = execution.tags.get("datenstrecke.lock", "")
        return Outcome(model=manifest, metrics=metrics, report=Report(importance=importance_compute(model)))

    def measure(
        self, frame: pl.DataFrame, features: list[str], params: dict[str, Any], execution: Execution
    ) -> dict[str, float]:
        estimator = estimator_build(self.estimator, params, self.seed)
        if VALIDATION in execution.frames:
            held = execution.frames[VALIDATION].collect().filter(pl.col(self.target).is_not_null())
            return model_measure(model_fit(estimator, frame, self.target, features, params), held)
        if self.measured.folds:
            return self.cross_validate(estimator, frame, features)
        rest, held = self.holdout(frame, estimator)
        return model_measure(model_fit(estimator, rest, self.target, features, params), held)

    def holdout(self, frame: pl.DataFrame, estimator: Any) -> tuple[pl.DataFrame, pl.DataFrame]:
        from sklearn.model_selection import train_test_split

        labels = frame.get_column(self.target)
        rarest = min(labels.value_counts()["count"].to_list())
        stratify = labels.to_numpy() if task_of(estimator) == "classification" and rarest > 1 else None
        rest, held = train_test_split(
            range(frame.height), test_size=self.measured.holdout, random_state=self.seed, stratify=stratify
        )
        return frame[rest], frame[held]

    def cross_validate(self, estimator: Any, frame: pl.DataFrame, features: list[str]) -> dict[str, float]:
        from sklearn.model_selection import KFold, StratifiedKFold

        classify = task_of(estimator) == "classification"
        folds = (StratifiedKFold if classify else KFold)(self.measured.folds, shuffle=True, random_state=self.seed)
        labels = frame.get_column(self.target).to_numpy()
        found = []
        for rest, held in folds.split(labels, labels):
            model = model_fit(estimator, frame[rest], self.target, features, {})
            part = frame[held]
            rows = matrix(part, features)
            scores = model.estimator.predict_proba(rows) if hasattr(model.estimator, "predict_proba") else None
            truth = part.get_column(self.target).to_numpy()
            found.append(metrics_compute(model.task, truth, model.estimator.predict(rows), scores, model.classes))
        return {name: sum(item[name] for item in found) / len(found) for name in found[0]}

    def search(
        self, frame: pl.DataFrame, features: list[str], params: dict[str, Any], execution: Execution
    ) -> tuple[dict[str, Any], list[Trial]]:
        import optuna

        assert self.tune
        tune = self.tune
        metric = self.main_metric(task_of(estimator_build(self.estimator, params, self.seed)))
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        def suggest(trial: Any, name: str, space: Space) -> Any:
            if space.whole:
                return trial.suggest_int(name, *space.whole, log=space.log)
            if space.real:
                return trial.suggest_float(name, *space.real, log=space.log)
            return trial.suggest_categorical(name, space.choice)

        def objective(trial: Any) -> float:
            chosen = {name: suggest(trial, name, space) for name, space in tune.space.items()}
            found = self.measure(frame, features, {**params, **chosen}, execution)
            if metric not in found:
                raise DefinitionError(f"No metric {metric}. Available: {', '.join(found)}", field="metric")
            return found[metric]

        study = optuna.create_study(
            direction="minimize" if metric in LOWER_IS_BETTER else "maximize",
            sampler=optuna.samplers.TPESampler(seed=self.seed),
        )
        timeout = duration_parse(tune.timeout).total_seconds() if tune.timeout else None
        study.optimize(objective, n_trials=tune.trials, timeout=timeout)
        trials = [Trial(params=trial.params, value=trial.value) for trial in study.trials if trial.value is not None]
        return {**params, **study.best_params}, trials
