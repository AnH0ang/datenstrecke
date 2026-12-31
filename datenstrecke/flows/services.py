"""Questions about a project that need its sources, its connections or its Python code.

The API never does that itself. It starts a task on the interactive pool and waits for the answer.
"""

import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.selectors import overrides_check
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
from datenstrecke.runs.selectors.runs import durations_usual
from datenstrecke.runs.selectors.snapshots import snapshots_find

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


def check_run(*, project: Project, environment: str, overrides: dict[str, str]) -> dict[str, Any]:
    """Diagnostics, derived schemas and the state of every step, for the files as they are being edited."""
    return task_run(project=project, environment=environment, task="inspect", overrides=overrides_check(overrides))


def flow_tests_run(
    *, project: Project, environment: str, ref: str = "", overrides: dict[str, str] | None = None
) -> dict[str, Any]:
    """The flow tests of a branch, or of one of its commits, against their fixtures.

    `overrides` are flows, tests and fixtures that are not saved yet, to try a test before it is.
    """
    commit = repositories.commit_get(project.folder, ref).id if ref else ""
    unsaved = overrides_check(overrides or {}, tests=True)
    return task_run(project=project, environment=environment, commit=commit, task="test", overrides=unsaved)


def plan_create(
    *,
    project: Project,
    environment: str,
    ref: str = "",
    targets: list[str],
    force: bool,
    params: dict[str, Any],
    run_date: date | None,
) -> dict[str, Any]:
    """The plan of a build that does not run, with how long steps usually take and who has the snapshots they reuse."""
    commit = ref or environment_commit(project=project, environment=environment)
    day = {"run_date": run_date.isoformat()} if run_date else {}
    plan = task_run(
        project=project,
        environment=environment,
        commit=commit,
        task="plan",
        targets=targets,
        force=force,
        params=params,
        **day,
    )
    nodes = [step["node"] for step in plan["steps"]]
    usual = durations_usual(project=project, nodes=nodes, environment=environment)
    reused = {
        dataset: step["fingerprint"]
        for step in plan["steps"]
        if step["action"] == "reuse"
        for dataset in step["stored"]
    }
    found = snapshots_find(project=project, environment=environment, fingerprints=reused)
    steps = [
        {
            **step,
            "usual_duration": usual.get(step["node"]),
            "found_in": next((found[dataset] for dataset in step["stored"] if dataset in found), ""),
        }
        for step in plan["steps"]
    ]
    return {**plan, "steps": steps}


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


def rows_run(*, project: Project, environment: str, task: str, **values: Any) -> tuple[dict[str, Any], bytes]:
    """Run a task that answers with rows. They come through the store, because they are too large for Temporal."""
    store = store_open(project.folder)
    path = preview_path(store, uuid.uuid4().hex)
    try:
        answer = task_run(project=project, environment=environment, task=task, frame=path, **values)
        return answer, store.files.cat_file(path)
    finally:
        store.delete(path)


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
