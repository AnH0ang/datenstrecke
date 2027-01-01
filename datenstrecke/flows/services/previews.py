from typing import Any

from datenstrecke.flows.selectors import overrides_check
from datenstrecke.flows.services.tasks import rows_run, task_run
from datenstrecke.projects.models import Project


def preview_start(
    *,
    project: Project,
    environment: str,
    overrides: dict[str, str],
    request: dict[str, Any],
    params: dict[str, Any],
) -> tuple[dict[str, Any], bytes]:
    """Rows of a dataset or of a transform as an Arrow stream, with what is known about them."""
    return rows_run(
        project=project,
        environment=environment,
        task="preview",
        overrides=overrides_check(overrides),
        preview=request,
        params=params,
    )


def profile_run(
    *,
    project: Project,
    environment: str,
    overrides: dict[str, str],
    request: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    """What the columns of a preview hold, and the steps that fit them."""
    return task_run(
        project=project,
        environment=environment,
        task="profile",
        overrides=overrides_check(overrides),
        preview=request,
        params=params,
    )
