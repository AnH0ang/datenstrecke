from collections.abc import Callable
from typing import Any

from temporalio import activity

from datenstrecke.server import config
from datenstrecke.server.domain.flows import tasks
from datenstrecke.server.integrations.temporal import beating


@activity.defn
async def task_execute(request: dict[str, Any]) -> dict[str, Any]:
    async with beating(), config.alchemy.open() as session:
        return await tasks.task_execute(session, request)


ACTIVITIES: list[Callable[..., Any]] = [task_execute]
