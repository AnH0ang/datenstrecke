from typing import Any

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.plan import Plan
from datenstrecke.integrations import temporal
from datenstrecke.runs.models import NodeExecution, Pool, Run


def pool_list() -> list[dict[str, Any]]:
    running = NodeExecution.objects.filter(
        status=NodeExecution.Status.RUNNING, run__status=Run.Status.RUNNING
    ).select_related("run")
    busy = [Plan.model_validate(item.run.plan).step(item.node).pool for item in running]
    found = []
    for pool in Pool.objects.order_by("name"):
        try:
            workers, online = temporal.pool_workers(pool.name), True
        except ApplicationError:
            workers, online = [], False
        found.append(
            {
                "id": pool.id,
                "name": pool.name,
                "description": pool.description,
                "reachable": online,
                "workers": workers,
                "running": busy.count(pool.name),
            }
        )
    return found
