"""The server's side of MLflow: the alias that follows a pointer. Training logs from the runtime."""

import logging
import re

from django.conf import settings

logger = logging.getLogger(__name__)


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
        logger.warning("MLflow alias of %s/%s was not set: %s", project, node, error)
