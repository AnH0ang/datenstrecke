from collections.abc import Callable
from typing import Any

from temporalio import activity

from datenstrecke.flows.services import tasks
from datenstrecke.runs.activities import beat


@activity.defn
def task_execute(request: dict[str, Any]) -> dict[str, Any]:
    return tasks.task_execute(request=request, beat=beat)


ACTIVITIES: list[Callable] = [task_execute]
