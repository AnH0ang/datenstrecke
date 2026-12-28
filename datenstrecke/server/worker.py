"""One process that does the work of a pool."""

import asyncio

import structlog

from datenstrecke.server.domain.flows import activities as flow_activities
from datenstrecke.server.domain.flows import workflows as flow_workflows
from datenstrecke.server.domain.notebooks import activities as notebook_activities
from datenstrecke.server.domain.notebooks import workflows as notebook_workflows
from datenstrecke.server.domain.runs import activities as run_activities
from datenstrecke.server.domain.runs import workflows as run_workflows
from datenstrecke.server.domain.runs.services.environments import environments_warm
from datenstrecke.server.domain.runs.services.snapshots import retention_schedule
from datenstrecke.server.integrations.engines import RESERVE
from datenstrecke.server.integrations.temporal import DEFAULT, INTERACTIVE, worker_run
from datenstrecke.server.settings import settings_get

logger = structlog.get_logger(__name__)

WORKFLOWS = [*run_workflows.WORKFLOWS, *flow_workflows.WORKFLOWS, *notebook_workflows.WORKFLOWS]
ACTIVITIES = [*run_activities.ACTIVITIES, *flow_activities.ACTIVITIES, *notebook_activities.ACTIVITIES]


async def pool_serve(pool: str) -> None:
    warming = asyncio.create_task(environments_warm()) if pool == INTERACTIVE else None
    if pool == INTERACTIVE:
        RESERVE.size = settings_get().server.ready_engines
    if pool == DEFAULT:
        await retention_schedule()
    logger.info("worker started", pool=pool)
    await worker_run(pool=pool, workflows=WORKFLOWS, activities=ACTIVITIES)
    await RESERVE.close()
    if warming:
        warming.cancel()
