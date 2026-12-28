"""Questions about the rows of an environment that belong to no flow. The runtime answers them, as it does previews."""

from typing import Any

from pydantic import ValidationError

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.explorations.request_trial import RequestTrial
from datenstrecke.flows.services import rows_run, task_run
from datenstrecke.projects.models import Project


def exploration_run(*, project: Project, environment: str, type: str, **values: Any) -> dict[str, Any]:
    """Numbers about a dataset or a query."""
    return task_run(project=project, environment=environment, task="explore", exploration={"type": type, **values})


def exploration_rows(*, project: Project, environment: str, **values: Any) -> tuple[dict[str, Any], bytes]:
    """One page of rows as an Arrow stream, with what is known about them."""
    return rows_run(project=project, environment=environment, task="explore", exploration={"type": "rows", **values})


def request_try(*, project: Project, environment: str, connection: str, **values: Any) -> dict[str, Any]:
    """Send one request to a web service, and say what came back."""
    try:
        RequestTrial.model_validate({"connection": connection, **values})
    except ValidationError as error:
        first = error.errors()[0]
        field = ".".join(map(str, first["loc"]))
        raise ApplicationError(f"{field}: {first['msg'].removeprefix('Value error, ')}", code="invalid") from error
    return exploration_run(project=project, environment=environment, type="request", connection=connection, **values)
