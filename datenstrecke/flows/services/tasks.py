"""Questions about a project that need its sources, its connections or its Python code.

The API never does that itself. It starts a task on the interactive pool and waits for the answer.
"""

import uuid
from collections.abc import Callable
from typing import Any

import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.integrations.runtime import InfrastructureError, runtime_run
from datenstrecke.integrations.store import preview_path, store_open
from datenstrecke.organizations.models import UsageRecord
from datenstrecke.organizations.services.limits import limit_compute_check
from datenstrecke.organizations.services.usage import usage_timed
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors.projects import environment_commit
from datenstrecke.runs.selectors.payloads import payload_get, tenancy_get

logger = structlog.get_logger(__name__)


def task_run(*, project: Project, environment: str, task: str, commit: str = "", **values: Any) -> dict[str, Any]:
    """Run one task on the interactive pool and wait for its answer."""
    if not temporal.pool_workers(temporal.INTERACTIVE):
        logger.warning("interactive pool is offline", project=project.slug, task=task)
        raise ApplicationError(
            _("The interactive pool is offline, so previews and checks do not work"), code="pool_offline"
        )
    request = {
        "project": project.slug,
        "environment": environment,
        "commit": commit or environment_commit(project=project, environment=environment),
        "task": task,
        **values,
    }
    limit_compute_check(organization=project.organization)
    # The first task of a project may install its environment, so the patience is long.
    answer = temporal.workflow_run(
        "task", request, id=f"task:{uuid.uuid4()}", pool=temporal.INTERACTIVE, timeout=120, fair=project.space
    )
    if answer["error"]:
        raise ApplicationError(answer["error"], code=answer["code"])
    return answer["value"]


def task_execute(*, request: dict[str, Any], beat: Callable[[], None]) -> dict[str, Any]:
    """The worker's side of `task_run`."""
    values = dict(request)
    slug = values.pop("project")
    try:
        project = get_object(Project, slug=slug)
        payload, secrets = payload_get(project=project, **values)
        checkout = repositories.checkout(project.folder, request["commit"])
        tenancy = tenancy_get(project=project)
        with usage_timed(project=project, kind=UsageRecord.Kind.TASK, detail=request["task"]):
            value = runtime_run(checkout=checkout, payload=payload, secrets=secrets, tenancy=tenancy, beat=beat)
    except ApplicationError as error:
        return {"value": None, "error": error.message, "code": error.code}
    except InfrastructureError as error:
        logger.error("task failed", project=slug, task=request["task"], error=str(error))
        return {"value": None, "error": str(error), "code": "infrastructure"}
    return {"value": value, "error": "", "code": ""}


def rows_run(*, project: Project, environment: str, task: str, **values: Any) -> tuple[dict[str, Any], bytes]:
    """Run a task that answers with rows. They come through the store, because they are too large for Temporal."""
    store = store_open(project.folder)
    path = preview_path(store, uuid.uuid4().hex)
    try:
        answer = task_run(project=project, environment=environment, task=task, frame=path, **values)
        return answer, store.files.cat_file(path)
    finally:
        store.delete(path)
