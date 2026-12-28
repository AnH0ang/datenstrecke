"""Questions about a project that need its sources, its connections or its Python code.

The API never answers them itself. It starts a task on the interactive pool and waits for the answer.
"""

import time
import uuid
from typing import Any

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.definitions import environment_commit
from datenstrecke.server.domain.runs.payloads import payload_make
from datenstrecke.server.integrations import repositories, temporal
from datenstrecke.server.integrations.runtime import InfrastructureError, runtime_run
from datenstrecke.server.integrations.store import preview_path, store_open
from datenstrecke.server.lib.exceptions import ApplicationError, NotFoundError

logger = structlog.get_logger(__name__)

SEEN: dict[str, float] = {}
"""When a worker of a pool was seen last. Asking Temporal takes as long as a short task."""
FRESH = 10


async def pool_check(pool: str) -> None:
    """A task on a pool without workers would wait for its whole time limit."""
    if time.monotonic() - SEEN.get(pool, -FRESH) < FRESH:
        return
    if not await temporal.pool_workers(pool):
        logger.warning("pool is offline", pool=pool)
        raise ApplicationError(
            "The interactive pool is offline, so previews and checks do not work", code="pool_offline"
        )
    SEEN[pool] = time.monotonic()


async def task_run(
    session: Session, project: m.Project, environment: str, task: str, *, commit: str = "", **values: Any
) -> dict[str, Any]:
    """Run one task on the interactive pool and wait for its answer."""
    # That can take two minutes, and nobody needs the database meanwhile. Kept connections would block every other
    # request once the pool is empty.
    await session.commit()
    await pool_check(temporal.INTERACTIVE)
    request = {
        "project": project.slug,
        "environment": environment,
        "commit": commit or await environment_commit(project, environment),
        "task": task,
        **values,
    }
    # The first task of a project may install its environment, so the patience is long.
    answer = await temporal.workflow_run(
        "task", request, id=f"task:{uuid.uuid4()}", pool=temporal.INTERACTIVE, timeout=120
    )
    if answer["error"]:
        raise ApplicationError(answer["error"], code=answer["code"])
    return answer["value"]


async def rows_run(
    session: Session, project: m.Project, environment: str, task: str, **values: Any
) -> tuple[dict[str, Any], bytes]:
    """Run a task that answers with rows. They come through the store, because they are too large for Temporal."""
    store = store_open(project.slug)
    path = preview_path(store, uuid.uuid4().hex)
    try:
        answer = await task_run(session, project, environment, task, frame=path, **values)
        return answer, await sync_to_thread(store.files.cat_file, path)
    finally:
        await sync_to_thread(store.delete, path)


async def task_execute(session: Session, request: dict[str, Any]) -> dict[str, Any]:
    """The worker's side of `task_run`."""
    values = dict(request)
    slug = values.pop("project")
    try:
        project = await session.scalar(select(m.Project).where(m.Project.slug == slug))
        if project is None:
            raise NotFoundError
        payload, secrets = await payload_make(session, project, **values)
        await session.commit()
        checkout = await sync_to_thread(repositories.checkout, slug, request["commit"])
        value = await runtime_run(checkout=checkout, payload=payload, secrets=secrets)
    except ApplicationError as error:
        return {"value": None, "error": error.message, "code": error.code}
    except InfrastructureError as error:
        logger.error("task failed", project=slug, task=request["task"], error=str(error))
        return {"value": None, "error": str(error), "code": "infrastructure"}
    return {"value": value, "error": "", "code": ""}
