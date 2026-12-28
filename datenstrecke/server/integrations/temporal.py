"""The only place that talks to Temporal."""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any

import structlog
from temporalio import activity
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleState,
    ScheduleUpdate,
    WorkflowFailureError,
)
from temporalio.exceptions import TimeoutError as TemporalTimeout
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import Worker

from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.settings import settings_get

logger = structlog.get_logger(__name__)

DEFAULT = "default"
INTERACTIVE = "interactive"

CLIENTS: dict[asyncio.AbstractEventLoop, Client] = {}
"""The one connection of this process. It belongs to the event loop that opened it."""


@asynccontextmanager
async def connected(timeout: float = 30) -> AsyncGenerator[Client]:
    """The client. When Temporal is away, the error says so, whatever it was that failed."""
    loop = asyncio.get_running_loop()
    try:
        async with asyncio.timeout(timeout):
            if loop not in CLIENTS:
                CLIENTS[loop] = await Client.connect(settings_get().temporal.address)
            yield CLIENTS[loop]
    except (RPCError, RuntimeError, TimeoutError) as error:
        if isinstance(error, RPCError) and error.status == RPCStatusCode.NOT_FOUND:
            raise
        logger.warning("temporal cannot be reached", error=str(error))
        raise ApplicationError("The workflow service cannot be reached", code="temporal_offline") from error


async def workflow_start(name: str, *args: Any, id: str, pool: str = DEFAULT) -> None:
    async with connected() as client:
        await client.start_workflow(name, args=args, id=id, task_queue=pool)


async def workflow_run(name: str, *args: Any, id: str, pool: str, timeout: float) -> Any:
    """Start a workflow and wait for its result."""
    limit = timedelta(seconds=timeout)
    try:
        async with connected(timeout + 10) as client:
            return await client.execute_workflow(name, args=args, id=id, task_queue=pool, execution_timeout=limit)
    except WorkflowFailureError as error:
        cause: BaseException = error.cause
        while cause.__cause__ is not None:
            cause = cause.__cause__
        if isinstance(cause, TemporalTimeout):
            raise ApplicationError("This took too long and was stopped", code="timeout") from error
        raise ApplicationError(str(cause), code="task_failed") from error


async def workflow_cancel(id: str) -> None:
    try:
        async with connected() as client:
            await client.get_workflow_handle(id).cancel()
    except RPCError:
        logger.info("workflow has already ended", workflow=id)


async def workflow_signal(id: str, signal: str, *args: Any) -> None:
    try:
        async with connected() as client:
            await client.get_workflow_handle(id).signal(signal, args=args)
    except RPCError as error:
        raise ApplicationError("The run has already ended", code="run_ended") from error


async def pool_workers(pool: str) -> list[dict[str, Any]]:
    """The workers that polled a pool in the last minutes. An empty list means that the pool is offline."""
    async with connected(10) as client:
        answer = await client.workflow_service.describe_task_queue(
            DescribeTaskQueueRequest(
                namespace=client.namespace,
                task_queue=TaskQueue(name=pool),
                task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY,
            )
        )
    return [
        {"identity": poller.identity, "seen_at": poller.last_access_time.ToDatetime().isoformat() + "Z"}
        for poller in answer.pollers
    ]


async def schedule_set(
    id: str, *, workflow: str, args: list[Any], cron: str, timezone: str, paused: bool, pool: str = DEFAULT
) -> None:
    """Create a schedule, or change it. A run that is still going skips the next one."""
    schedule = Schedule(
        action=ScheduleActionStartWorkflow(workflow, args=args, id=id, task_queue=pool),
        spec=ScheduleSpec(cron_expressions=[cron], time_zone_name=timezone),
        policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP),
        state=ScheduleState(paused=paused),
    )
    async with connected() as client:
        try:
            await client.create_schedule(id, schedule)
        except ScheduleAlreadyRunningError:
            await client.get_schedule_handle(id).update(lambda _: ScheduleUpdate(schedule=schedule))


async def schedule_delete(id: str) -> None:
    try:
        async with connected() as client:
            await client.get_schedule_handle(id).delete()
    except RPCError:
        logger.info("schedule does not exist", schedule=id)


async def schedule_list(prefix: str) -> dict[str, datetime | None]:
    """Schedules by id, each with its next time."""
    found: dict[str, datetime | None] = {}
    async with connected() as client:
        async for item in await client.list_schedules():
            if item.id.startswith(prefix) and item.info:
                following = item.info.next_action_times
                found[item.id] = following[0] if following else None
    return found


@asynccontextmanager
async def beating() -> AsyncGenerator[None]:
    """Say that an activity is alive for as long as it works.

    A cancel reaches a worker with the answer to a heartbeat. Temporal then cancels the task of the activity.
    """

    async def beat() -> None:
        while True:
            activity.heartbeat()
            await asyncio.sleep(2)

    task = asyncio.create_task(beat())
    try:
        yield
    finally:
        task.cancel()


async def worker_run(*, pool: str, workflows: list[type], activities: list[Callable[..., Any]]) -> None:
    async with connected() as client:
        worker = Worker(
            client,
            task_queue=pool,
            workflows=workflows,
            activities=activities,
            max_concurrent_activities=settings_get().server.worker_threads,
            graceful_shutdown_timeout=timedelta(seconds=30),
            # Heartbeats must not be held back, because a cancel comes with the answer to one.
            max_heartbeat_throttle_interval=timedelta(seconds=2),
        )
    await worker.run()
