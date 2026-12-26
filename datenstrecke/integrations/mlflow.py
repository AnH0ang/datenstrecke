"""The server's side of MLflow: the alias that follows a pointer. Training logs from the runtime."""

import re

import structlog
from django.conf import settings

logger = structlog.get_logger(__name__)


def alias_of(environment: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", environment)


def model_alias_set(*, project: str, node: str, environment: str, version: str) -> None:
    """The pointer in Postgres is the truth. If MLflow is away, the alias catches up at the next move."""
    import mlflow
    from mlflow.exceptions import MlflowException

    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_workspace(project)
        mlflow.MlflowClient().set_registered_model_alias(node, alias_of(environment), version)
    except (MlflowException, OSError) as error:
        logger.warning("mlflow alias was not set", project=project, node=node, error=str(error))
