"""The server's side of MLflow: the alias that follows a pointer. Training logs from the runtime."""

import re
from pathlib import Path

import structlog
from django.conf import settings

logger = structlog.get_logger(__name__)


def model_alias_set(*, workspace: str, node: str, environment: str, version: str) -> None:
    """The pointer in Postgres is the truth. If MLflow is away, the alias catches up at the next move."""
    import mlflow
    from mlflow.exceptions import MlflowException

    alias = re.sub(r"[^A-Za-z0-9_-]", "-", environment)
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_workspace(workspace)
        mlflow.MlflowClient().set_registered_model_alias(node, alias, version)
    except (MlflowException, OSError) as error:
        logger.warning("mlflow alias was not set", workspace=workspace, node=node, error=str(error))


def models_delete(*, workspace: str) -> None:
    """Delete the workspace of a project that is gone: its models with all versions, its runs and their files.

    A workspace has the name of the folder of its project, so nothing of another one is in it.
    """
    import mlflow
    from mlflow.entities import ViewType
    from mlflow.exceptions import MlflowException

    log = logger.bind(workspace=workspace)
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_workspace(workspace)
        for experiment in mlflow.search_experiments(view_type=ViewType.ALL):
            files_delete(workspace=workspace, location=experiment.artifact_location)
        mlflow.delete_workspace(workspace, mode="CASCADE")
        log.info("mlflow workspace deleted")
    except (MlflowException, OSError) as error:
        # A project that never trained a model has no workspace.
        if getattr(error, "error_code", "") != "RESOURCE_DOES_NOT_EXIST":
            log.error("mlflow may still have the workspace of a deleted project", error=str(error))


def model_download(*, workspace: str, uri: str, folder: Path) -> bool:
    """The files of a version of a model. Whether they could be had."""
    import mlflow
    from mlflow.exceptions import MlflowException

    try:
        folder.mkdir(parents=True, exist_ok=True)
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_workspace(workspace)
        mlflow.artifacts.download_artifacts(artifact_uri=uri, dst_path=str(folder))
    except (MlflowException, OSError) as error:
        logger.warning("the files of a model could not be read", workspace=workspace, uri=uri, error=str(error))
        return False
    return True


def files_delete(*, workspace: str, location: str) -> None:
    """Delete the files of an experiment, which MLflow leaves behind when it deletes a workspace."""
    from mlflow.exceptions import MlflowException
    from mlflow.store.artifact import artifact_repository_registry as repositories

    # People can send the files of a workspace somewhere else. What is not in the folder of the project stays.
    if not location.startswith(f"mlflow-artifacts:/workspaces/{workspace}/"):
        return
    try:
        repositories.get_artifact_repository(location).delete_artifacts()
    except (MlflowException, OSError) as error:
        logger.error(
            "mlflow still has files of a deleted project", workspace=workspace, location=location, error=str(error)
        )
