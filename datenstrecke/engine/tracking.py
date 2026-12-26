"""The one place where datenstrecke meets MLflow, and where Polars frames are converted for it."""

import logging
import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.dtypes import type_parse

if TYPE_CHECKING:
    from datenstrecke.engine.learning import Model


class ModelManifest(BaseModel):
    """What a snapshot of a model records. The model itself lives in MLflow."""

    uri: str
    version: str
    run_id: str
    task: str
    target: str
    features: list[str]
    classes: list[Any] = []
    schema_: dict[str, str] = {}
    params: dict[str, Any] = {}
    added: dict[str, str] = {}
    trained_on: str = ""
    """Reference and fingerprint of the training data, as `node.output@fingerprint`."""
    metric: str = ""
    """The metric that versions are compared by."""
    lock: str = ""
    """Hash of the lockfile that the model was trained with."""


class Trial(BaseModel):
    params: dict[str, Any]
    value: float


@dataclass(frozen=True)
class Tracker:
    uri: str
    workspace: str | None = None
    artifacts: str | None = None
    environment: dict[str, str] = field(default_factory=dict)

    @classmethod
    def local(cls, directory: Path) -> "Tracker":
        directory.mkdir(parents=True, exist_ok=True)
        return cls(uri=f"sqlite:///{directory / 'mlflow.db'}", artifacts=(directory / "mlartifacts").as_uri())

    def connect(self) -> Any:
        os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
        os.environ.setdefault("MLFLOW_ENABLE_PROGRESS_BAR", "false")
        warnings.filterwarnings("ignore", module=r"mlflow\..*")
        import mlflow

        # Its notes about pickle, pip and schemas repeat on every build and say nothing about the project.
        logging.getLogger("mlflow").setLevel(logging.ERROR)
        logging.getLogger("alembic").setLevel(logging.ERROR)
        mlflow.set_tracking_uri(self.uri)
        if self.workspace:
            if self.workspace not in {item.name for item in mlflow.list_workspaces()}:
                mlflow.create_workspace(self.workspace)
            mlflow.set_workspace(self.workspace)
        return mlflow

    def experiment(self, mlflow: Any, name: str) -> str:
        found = mlflow.get_experiment_by_name(name)
        if found:
            return found.experiment_id
        location = f"{self.artifacts}/{name}" if self.artifacts else None
        return mlflow.create_experiment(name, artifact_location=location)

    def model_log(
        self,
        *,
        name: str,
        model: "Model",
        frame: pl.DataFrame,
        trained_on: str,
        tags: dict[str, str],
        trials: list[Trial] | None = None,
    ) -> ModelManifest:
        """A run with parameters, metrics, trials and data, and a new version of the registered model."""
        mlflow = self.connect()
        from mlflow import sklearn as flavor

        experiment = self.experiment(mlflow, name)
        digest = trained_on.rsplit("@", 1)[-1]
        with mlflow.start_run(experiment_id=experiment, tags=tags) as run:
            mlflow.log_params(model.params)
            mlflow.log_metrics(model.metrics)
            data = mlflow.data.from_polars(frame, source=trained_on, name=trained_on.split("@")[0], digest=digest)
            mlflow.log_input(data, context="training")
            for number, trial in enumerate(trials or []):
                with mlflow.start_run(experiment_id=experiment, run_name=f"trial-{number}", nested=True):
                    mlflow.log_params(trial.params)
                    mlflow.log_metric("objective", trial.value)
            logged = flavor.log_model(
                model.estimator,
                name="model",
                registered_model_name=name,
                signature=signature_of(model),
                serialization_format="cloudpickle",
                pip_requirements=[],
            )
        return ModelManifest(
            uri=f"models:/{name}/{logged.registered_model_version}",
            version=str(logged.registered_model_version),
            run_id=run.info.run_id,
            task=model.task,
            target=model.target,
            features=model.features,
            classes=model.classes,
            schema_=model.schema,
            params=model.params,
            added={column: str(dtype) for column, dtype in model.added().items()},
            trained_on=trained_on,
        )

    def model_load(self, manifest: ModelManifest, metrics: dict[str, float]) -> "Model":
        from datenstrecke.engine.learning import Model

        self.connect()
        from mlflow import sklearn as flavor

        return Model(
            manifest=manifest,
            estimator=flavor.load_model(manifest.uri),
            features=manifest.features,
            target=manifest.target,
            metrics=metrics,
            params=manifest.params,
            schema=manifest.schema_,
        )

    def evaluation_log(
        self, manifest: ModelManifest, node: str, metrics: dict[str, float], frame: pl.DataFrame
    ) -> None:
        """Metrics on the model's run, with MLflow's own evaluation report. It takes pandas frames only."""
        mlflow = self.connect()
        with mlflow.start_run(run_id=manifest.run_id):
            mlflow.log_metrics({f"{node}_{name}": value for name, value in metrics.items()})
            columns = [*manifest.features, manifest.target, "prediction"]
            mlflow.models.evaluate(
                data=frame.select(columns).to_pandas(),
                targets=manifest.target,
                predictions="prediction",
                model_type="classifier" if manifest.task == "classification" else "regressor",
                evaluator_config={"log_model_explainability": False, "metric_prefix": f"{node}_"},
            )


def signature_of(model: "Model") -> Any:
    """MLflow cannot infer types from Polars frames, so the signature comes from the Polars schema."""
    from mlflow.models.signature import ModelSignature
    from mlflow.types import ColSpec, DataType, Schema

    def spec(name: str, dtype: pl.DataType) -> ColSpec:
        if dtype == pl.Boolean:
            return ColSpec(DataType.boolean, name)
        if dtype.is_integer():
            small = dtype in (pl.Int8, pl.Int16, pl.Int32, pl.UInt8, pl.UInt16)
            return ColSpec(DataType.integer if small else DataType.long, name)
        if dtype.is_numeric():
            return ColSpec(DataType.float if dtype == pl.Float32 else DataType.double, name)
        return ColSpec(DataType.string, name)

    inputs: list[Any] = [spec(name, type_parse(text)) for name, text in model.schema.items()]
    return ModelSignature(inputs=Schema(inputs), outputs=Schema([spec("prediction", model.added()["prediction"])]))
