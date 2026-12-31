"""The one place where datenstrecke meets MLflow, and where Polars frames are converted for it."""

import logging
import os
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

from datenstrecke.core.dtypes import type_parse
from datenstrecke.core.relay import UNIX, socket_file_open
from datenstrecke.learning.contest import Trial
from datenstrecke.learning.inputs import inputs_describe
from datenstrecke.learning.model import Model, ModelManifest
from datenstrecke.steps.loading import modules_entered


@dataclass(frozen=True)
class Tracker:
    uri: str
    workspace: str | None = None
    artifacts: str | None = None

    @classmethod
    def local(cls, directory: Path) -> "Tracker":
        directory.mkdir(parents=True, exist_ok=True)
        return cls(uri=f"sqlite:///{directory / 'mlflow.db'}", artifacts=(directory / "mlartifacts").as_uri())

    def connect(self) -> Any:
        os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
        os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
        os.environ.setdefault("MLFLOW_ENABLE_PROGRESS_BAR", "false")
        # Two lines for each trial would drown what the log says about them.
        os.environ.setdefault("MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT", "true")
        warnings.filterwarnings("ignore", module=r"mlflow\..*")
        import mlflow

        # Its notes about pickle, pip and schemas repeat on every build and say nothing about the project.
        logging.getLogger("mlflow").setLevel(logging.ERROR)
        logging.getLogger("alembic").setLevel(logging.ERROR)
        if self.uri.startswith(UNIX):
            # In a jail. What is at the other end knows the workspace, and has made it.
            mlflow.set_tracking_uri(socket_file_open(self.uri))
            return mlflow
        mlflow.set_tracking_uri(self.uri)
        if self.workspace:
            if self.workspace not in {item.name for item in mlflow.list_workspaces()}:
                try:
                    mlflow.create_workspace(self.workspace)
                except mlflow.MlflowException as error:
                    # Another step of the same run was faster.
                    if error.error_code != "RESOURCE_ALREADY_EXISTS":
                        raise
            mlflow.set_workspace(self.workspace)
        return mlflow

    def model_log(
        self,
        *,
        name: str,
        model: Model,
        frame: pl.DataFrame,
        tags: dict[str, str],
        metric: str = "",
        minimize: bool = False,
        trials: Sequence[Trial] = (),
        folds: Sequence[dict[str, float]] = (),
    ) -> ModelManifest:
        """A run with parameters, metrics, trials and data, and a new version of the registered model."""
        mlflow = self.connect()
        import cloudpickle
        from mlflow import sklearn as flavor

        # A class of the project goes into the version itself. What loads the model may have other code, or none.
        for module in modules_entered():
            cloudpickle.register_pickle_by_value(module)
        found = mlflow.get_experiment_by_name(name)
        location = f"{self.artifacts}/{name}" if self.artifacts else None
        experiment = found.experiment_id if found else mlflow.create_experiment(name, artifact_location=location)
        trained_on = tags.get("datenstrecke.input", "")
        dataset, _, fingerprint = trained_on.partition("@")
        with mlflow.start_run(experiment_id=experiment, tags=tags) as run:
            mlflow.log_params(model.params)
            mlflow.log_metrics(model.metrics)
            data = mlflow.data.from_polars(frame, source=trained_on, name=dataset, digest=fingerprint)
            mlflow.log_input(data, context="training")
            for number, fold in enumerate(folds if len(folds) > 1 else ()):
                mlflow.log_metrics({f"fold_{name}": value for name, value in fold.items()}, step=number)
            for number, trial in enumerate(trials):
                with mlflow.start_run(experiment_id=experiment, run_name=f"trial-{number}", nested=True):
                    mlflow.log_params({"candidate": trial.candidate, **trial.params})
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
            inputs=inputs_describe(frame, model.features),
            params=model.params,
            added={column: str(dtype) for column, dtype in model.added().items()},
            trained_on=trained_on,
            metric=metric,
            minimize=minimize,
            interval=model.interval,
            recipe=model.recipe,
            timeline=model.timeline,
            lock=tags.get("datenstrecke.lock", ""),
        )

    def model_load(
        self, manifest: ModelManifest, metrics: dict[str, float], sample: pl.DataFrame | None = None
    ) -> Model:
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
            interval=manifest.interval,
            recipe=manifest.recipe,
            sample=sample,
            names=manifest.classes if manifest.task == "clustering" else [],
            timeline=manifest.timeline,
        )

    def evaluation_log(
        self, manifest: ModelManifest, dataset: str, metrics: dict[str, float], frame: pl.DataFrame
    ) -> None:
        """Metrics on the model's run, with MLflow's own evaluation report. It takes pandas frames only."""
        mlflow = self.connect()
        with mlflow.start_run(run_id=manifest.run_id):
            mlflow.log_metrics({f"{dataset}_{name}": value for name, value in metrics.items()})
            # Whoever keeps predictions for later may keep them without the features.
            features = [name for name in manifest.features if name in frame.columns]
            mlflow.models.evaluate(
                data=frame.select(*features, manifest.target, "prediction").to_pandas(),
                targets=manifest.target,
                predictions="prediction",
                model_type="classifier" if manifest.task == "classification" else "regressor",
                evaluator_config={"log_model_explainability": False, "metric_prefix": f"{dataset}_"},
            )


def signature_of(model: Model) -> Any:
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
        return ColSpec(DataType.datetime if dtype in (pl.Date, pl.Datetime) else DataType.string, name)

    inputs: list[Any] = [spec(name, type_parse(text)) for name, text in model.schema.items()]
    return ModelSignature(inputs=Schema(inputs), outputs=Schema([spec("prediction", model.added()["prediction"])]))
