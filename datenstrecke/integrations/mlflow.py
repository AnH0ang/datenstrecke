"""The server's side of MLflow: the alias that follows a pointer. Training logs from the runtime."""

import re

import structlog
from django.conf import settings

logger = structlog.get_logger(__name__)


def model_alias_set(*, project: str, node: str, environment: str, version: str) -> None:
    """The pointer in Postgres is the truth. If MLflow is away, the alias catches up at the next move."""
    import mlflow
    from mlflow.exceptions import MlflowException

    alias = re.sub(r"[^A-Za-z0-9_-]", "-", environment)
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_workspace(project)
        mlflow.MlflowClient().set_registered_model_alias(node, alias, version)
    except (MlflowException, OSError) as error:
        logger.warning("mlflow alias was not set", project=project, node=node, error=str(error))


def models_delete(*, project: str) -> None:
    """Delete the workspace of a project that is gone: its models with all versions, its runs and their files.

    A workspace has the exact name of its project, so nothing of another one is in it. Without this, a new project with
    the same name would go on counting the versions of the old one.
    """
    import mlflow
    from mlflow.entities import ViewType
    from mlflow.exceptions import MlflowException

    log = logger.bind(project=project)
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_workspace(project)
        for experiment in mlflow.search_experiments(view_type=ViewType.ALL):
            files_delete(project=project, location=experiment.artifact_location)
        mlflow.delete_workspace(project, mode="CASCADE")
        log.info("mlflow workspace deleted")
    except (MlflowException, OSError) as error:
        # A project that never trained a model has no workspace.
        if getattr(error, "error_code", "") != "RESOURCE_DOES_NOT_EXIST":
            log.error("mlflow may still have the workspace of a deleted project", error=str(error))


def files_delete(*, project: str, location: str) -> None:
    """Delete the files of an experiment, which MLflow leaves behind when it deletes a workspace."""
    from mlflow.exceptions import MlflowException
    from mlflow.store.artifact import artifact_repository_registry as repositories

    # People can send the files of a workspace somewhere else. What is not in the folder of the project stays.
    if not location.startswith(f"mlflow-artifacts:/workspaces/{project}/"):
        return
    try:
        repositories.get_artifact_repository(location).delete_artifacts()
    except (MlflowException, OSError) as error:
        logger.error(
            "mlflow still has files of a deleted project", project=project, location=location, error=str(error)
        )
