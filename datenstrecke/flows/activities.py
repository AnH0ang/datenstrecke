from collections.abc import Callable
from typing import Any

from temporalio import activity

from datenstrecke.flows import services
from datenstrecke.runs.activities import beat


@activity.defn
def task_execute(request: dict[str, Any]) -> dict[str, Any]:
    return services.task_execute(request=request, beat=beat)


ACTIVITIES: list[Callable[..., Any]] = [task_execute]
