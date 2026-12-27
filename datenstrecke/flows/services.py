"""Questions about a project that need its sources, its connections or its Python code.

The API never does that itself. It starts a task on the interactive pool and waits for the answer.
"""

import uuid
from collections.abc import Callable
from typing import Any

import structlog
from django.shortcuts import get_object_or_404

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.project import MANIFEST, flow_files
from datenstrecke.integrations import temporal
from datenstrecke.integrations.runtime import InfrastructureError, runtime_run
from datenstrecke.integrations.store import preview_path, store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors import environment_commit

logger = structlog.get_logger(__name__)

PATIENCE = 120
"""Seconds. The first task of a project may install its environment, and says so when it takes longer."""


def overrides_check(overrides: dict[str, str]) -> dict[str, str]:
    """Unsaved text may replace flows and the manifest, never code."""
    allowed = {path for path in overrides if path == MANIFEST or path in flow_files(overrides)}
    if set(overrides) - allowed:
        raise ApplicationError("Only flows and the manifest can be tried before they are saved", code="invalid_path")
    return overrides


def task_run(*, project: Project, environment: str, task: str, commit: str = "", **values: Any) -> dict[str, Any]:
    """Run one task on the interactive pool and wait for its answer."""
    if not temporal.pool_workers(temporal.INTERACTIVE):
        logger.warning("interactive pool is offline", project=project.slug, task=task)
        raise ApplicationError(
            "The interactive pool is offline, so previews and checks do not work", code="pool_offline"
        )
    request = {
        "project": project.slug,
        "environment": environment,
        "commit": commit or environment_commit(project=project, environment=environment),
        "task": task,
        **values,
    }
    answer = temporal.workflow_run(
        "task", request, id=f"task:{uuid.uuid4()}", pool=temporal.INTERACTIVE, timeout=PATIENCE
    )
    if answer["error"]:
        raise ApplicationError(answer["error"], code=answer["code"])
    return answer["value"]


def task_execute(*, request: dict[str, Any], beat: Callable[[], None]) -> dict[str, Any]:
    """The worker's side of `task_run`."""
    from datenstrecke.runs.services import payload_build

    values = dict(request)
    project = get_object_or_404(Project, slug=values.pop("project"))
    commit, environment = values.pop("commit"), values.pop("environment")
    payload, secrets = payload_build(project=project, environment=environment, commit=commit, **values)
    checkout = repositories.checkout(project.slug, commit)
    try:
        value = runtime_run(checkout=checkout, payload=payload, secrets=secrets, beat=beat)
    except ApplicationError as error:
        return {"value": None, "error": error.message, "code": error.code}
    except InfrastructureError as error:
        logger.error(
            "task failed", project=project.slug, environment=environment, task=request["task"], error=str(error)
        )
        return {"value": None, "error": str(error), "code": "infrastructure"}
    return {"value": value, "error": "", "code": ""}


def preview_start(*, project: Project, environment: str, overrides: dict[str, str], request: dict[str, Any],
                  params: dict[str, Any]) -> tuple[dict[str, Any], bytes]:  # fmt: skip
    """Rows of a data node or of a transform as an Arrow stream, with what is known about them."""
    store = store_open(project.slug)
    path = preview_path(store, uuid.uuid4().hex)
    try:
        answer = task_run(
            project=project,
            environment=environment,
            task="preview",
            overrides=overrides_check(overrides),
            preview=request,
            params=params,
            frame=path,
        )
        with store.files.open(path, "rb") as file:
            return answer, file.read()
    finally:
        if store.files.exists(path):
            store.files.rm(path)
