from typing import Annotated, Any, ClassVar, Literal, Self

import polars as pl
from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.errors import DefinitionError, StepError, suggest
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.learning.estimators import estimator_build, estimator_class, task_of
from datenstrecke.engine.learning.features import features_choose
from datenstrecke.engine.learning.fitting import model_fit
from datenstrecke.engine.learning.metrics import model_measure
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.learning.report import Report, importance_compute
from datenstrecke.engine.tracking import Trial as SearchTrial
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import DATA, Port

MODEL = "model"
VALIDATION = "validation"


class Validation(BaseSpec):
    """How the metrics of a version are measured, when no dataset is wired to the input `validation`."""

    holdout: Annotated[float, Field(gt=0, lt=1)] | None = None
    folds: Annotated[int, Field(ge=2, le=20)] | None = None

    @model_validator(mode="after")
    def one_way(self) -> Self:
        if (self.holdout is None) == (self.folds is None):
            raise ValueError("Give one of holdout or folds")
        return self


class Space(BaseSpec):
    """The values that one parameter may take in a search."""

    whole: tuple[int, int] | None = Field(default=None, alias="int")
    real: tuple[float, float] | None = Field(default=None, alias="float")
    choice: list[Any] | None = None
    log: bool = False

    @model_validator(mode="after")
    def one_kind(self) -> Self:
        if sum(value is not None for value in (self.whole, self.real, self.choice)) != 1:
            raise ValueError("Give one of int, float or choice")
        return self

    def suggest(self, trial: Any, name: str) -> Any:
        if self.whole:
            return trial.suggest_int(name, *self.whole, log=self.log)
        if self.real:
            return trial.suggest_float(name, *self.real, log=self.log)
        return trial.suggest_categorical(name, self.choice)


class Tune(BaseSpec):
    trials: PositiveInt = 20
    timeout: Duration | None = None
    space: Annotated[dict[str, Space], Field(min_length=1)]


class Train(BaseTransform):
    """Fits a model on the input `data`. A table on the input `validation` measures it."""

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

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        for frame in trial.frames.values():
            features_choose(frame.collect_schema(), self.target, self.features, self.exclude)
        estimator = estimator_class(self.estimator)()
        # LightGBM and XGBoost take more parameters than they list.
        known = estimator.get_params() if not self.estimator.startswith(("lightgbm.", "xgboost.")) else self.params
        for name in self.params:
            if name not in known:
                message = f"{type(estimator).__name__} has no parameter {name}{suggest(name, known)}"
                raise DefinitionError(message, field=f"params.{name}")
        schema = trial.frames[DATA].collect_schema()
        added = {}
        if task_of(estimator) == "regression":
            added = {"prediction": "Float64"}
        elif schema[self.target] == pl.Boolean:
            added = {"prediction": "Boolean", "probability": "Float64"}
        features = features_choose(schema, self.target, self.features, self.exclude)
        return {MODEL: ModelSpec(target=self.target, features=features, added=added)}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        frame = execution.frames[DATA].collect()
        features = features_choose(frame.schema, self.target, self.features, self.exclude)
        frame = frame.filter(pl.col(self.target).is_not_null())
        if frame.is_empty():
            raise StepError(f"No row has a value in {self.target}")
        params, trials = execution.context.resolve(self.params), []
        task = task_of(estimator_build(self.estimator, params, self.seed))
        metric = self.metric or ("roc_auc" if task == "classification" else "rmse")
        if self.tune:
            params, trials = self.search(self.tune, metric, frame, features, params, execution)
        metrics = self.measure(frame, features, params, execution)
        # The version that is kept learns from every row. Its metrics come from rows it did not see.
        model = model_fit(estimator_build(self.estimator, params, self.seed), frame, self.target, features, params)
        model.metrics = metrics
        manifest = execution.tracker.model_log(
            name=self.outputs[MODEL], model=model, frame=frame, tags=execution.tags, metric=metric, trials=trials
        )
        report = Report(importance=importance_compute(model))
        return {MODEL: Outcome(model=manifest, metrics=metrics, report=report)}

    def measure(
        self, frame: pl.DataFrame, features: list[str], params: dict[str, Any], execution: Execution
    ) -> dict[str, float]:
        """The metrics on rows that the model did not learn from. Folds give the mean of each metric."""
        estimator = estimator_build(self.estimator, params, self.seed)
        if VALIDATION in execution.frames:
            held = execution.frames[VALIDATION].filter(pl.col(self.target).is_not_null()).collect()
            parts = [(frame, held)]
        else:
            parts = [(frame[rest], frame[held]) for rest, held in self.divide(frame, task_of(estimator))]
        found = [model_measure(model_fit(estimator, rest, self.target, features, params), held) for rest, held in parts]
        return {name: sum(metrics[name] for metrics in found) / len(found) for name in found[0]}

    def divide(self, frame: pl.DataFrame, task: str) -> Any:
        """Row numbers to learn from and to measure on, with the same share of each class where that is possible."""
        from sklearn.model_selection import KFold, StratifiedKFold, train_test_split

        validation = self.validation or Validation(holdout=0.2)
        labels = frame.get_column(self.target)
        if validation.folds:
            kind = StratifiedKFold if task == "classification" else KFold
            folds = kind(validation.folds, shuffle=True, random_state=self.seed)
            return folds.split(labels.to_numpy(), labels.to_numpy())
        alone = labels.value_counts()["count"].min() == 1
        stratify = labels.to_numpy() if task == "classification" and not alone else None
        rows = range(frame.height)
        return [train_test_split(rows, test_size=validation.holdout, random_state=self.seed, stratify=stratify)]

    def search(
        self,
        tune: Tune,
        metric: str,
        frame: pl.DataFrame,
        features: list[str],
        params: dict[str, Any],
        execution: Execution,
    ) -> tuple[dict[str, Any], list[SearchTrial]]:
        import optuna

        def objective(trial: Any) -> float:
            chosen = {name: space.suggest(trial, name) for name, space in tune.space.items()}
            found = self.measure(frame, features, {**params, **chosen}, execution)
            if metric not in found:
                raise DefinitionError(f"No metric {metric}. Available: {', '.join(found)}", field="metric")
            return found[metric]

        optuna.logging.set_verbosity(optuna.logging.WARNING)
        study = optuna.create_study(
            direction="minimize" if metric in ("log_loss", "rmse", "mae") else "maximize",
            sampler=optuna.samplers.TPESampler(seed=self.seed),
        )
        timeout = duration_parse(tune.timeout).total_seconds() if tune.timeout else None
        study.optimize(objective, n_trials=tune.trials, timeout=timeout)
        trials = [
            SearchTrial(params=trial.params, value=trial.value) for trial in study.trials if trial.value is not None
        ]
        return {**params, **study.best_params}, trials
