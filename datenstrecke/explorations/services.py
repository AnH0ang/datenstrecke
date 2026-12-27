"""Questions about the rows of an environment that belong to no flow. The runtime answers them, as it does previews."""

from typing import Any

from datenstrecke.flows.services import rows_run, task_run
from datenstrecke.projects.models import Project


def exploration_run(*, project: Project, environment: str, type: str, **values: Any) -> dict[str, Any]:
    """Numbers about a dataset or a query."""
    return task_run(project=project, environment=environment, task="explore", exploration={"type": type, **values})


def exploration_rows(*, project: Project, environment: str, **values: Any) -> tuple[dict[str, Any], bytes]:
    """One page of rows as an Arrow stream, with what is known about them."""
    return rows_run(project=project, environment=environment, task="explore", exploration={"type": "rows", **values})
