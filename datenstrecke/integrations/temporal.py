"""The only place that talks to Temporal."""

import asyncio
import threading
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timedelta
from functools import cache
from importlib import import_module
from typing import Any

import structlog
from django.apps import apps
from django.conf import settings
from django.db import close_old_connections, connection
from django.utils.module_loading import module_has_submodule
from django.utils.translation import gettext_noop as _
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleIntervalSpec,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleState,
    ScheduleUpdate,
    WorkflowFailureError,
)
from temporalio.common import Priority, WorkflowIDConflictPolicy
from temporalio.exceptions import TimeoutError as TemporalTimeout
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import ActivityInboundInterceptor, ExecuteActivityInput, Interceptor, Worker
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions

from datenstrecke.core.exceptions import ApplicationError

logger = structlog.get_logger(__name__)

DEFAULT = "default"
INTERACTIVE = "interactive"
NOTEBOOKS = "notebooks"
"""A queue that the workers of the interactive pool serve as well. A session lasts for hours, so it must not take a
place away from the previews."""
GIT = "git"
"""Another one of theirs. A sync with a git host waits for the checks that it asks the previews for."""


@cache
def loop_get() -> asyncio.AbstractEventLoop:
    """One event loop in its own thread, because Django's views are synchronous."""
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True, name="temporal").start()
    return loop


def waited[T](call: Coroutine[Any, Any, T], timeout: float = 30) -> T:
    # Nobody needs the database while waiting. Kept connections would block every other request once the pool is empty.
    if not connection.in_atomic_block:
        connection.close()
    try:
        return asyncio.run_coroutine_threadsafe(call, loop_get()).result(timeout)
    except (RPCError, RuntimeError) as error:
        if isinstance(error, RPCError) and error.status == RPCStatusCode.NOT_FOUND:
            raise
        logger.warning("temporal cannot be reached", error=str(error))
        raise ApplicationError(_("The workflow service cannot be reached"), code="temporal_offline") from error


CLIENTS: list[Client] = []
"""The one connection of this process."""


async def connected() -> Client:
    if not CLIENTS:
        tracing = []
        if settings.OPENTELEMETRY:
            from datenstrecke.integrations.telemetry import StartTracing

            tracing = [StartTracing()]
        CLIENTS.append(await Client.connect(settings.TEMPORAL_ADDRESS, interceptors=tracing))
    return CLIENTS[0]


def turn(fair: str) -> Priority:
    """Whoever waits for a worker comes up in turns, one for each organisation. So a hundred steps of one don't hold up
    the first step of another."""
    return Priority(fairness_key=fair or None)


def workflow_start(name: str, *args: Any, id: str, pool: str = DEFAULT, fair: str = "") -> None:
    """Start a workflow. One with the same id that still goes on is left alone. `fair` is the organisation, and what
    the workflow starts belongs to the same one."""
    going = WorkflowIDConflictPolicy.USE_EXISTING

    async def start() -> None:
        await (await connected()).start_workflow(
            name, args=args, id=id, task_queue=pool, id_conflict_policy=going, priority=turn(fair)
        )

    waited(start())


def workflow_run(name: str, *args: Any, id: str, pool: str, timeout: float, fair: str = "") -> Any:
    """Start a workflow and wait for its result. With an id that still goes on, wait for that one."""

    async def run() -> Any:
        limit = timedelta(seconds=timeout)
        client = await connected()
        return await client.execute_workflow(
            name,
            args=args,
            id=id,
            task_queue=pool,
            execution_timeout=limit,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
            priority=turn(fair),
        )

    try:
        return waited(run(), timeout + 10)
    except WorkflowFailureError as error:
        cause: BaseException = error.cause
        while cause.__cause__ is not None:
            cause = cause.__cause__
        if isinstance(cause, TemporalTimeout):
            raise ApplicationError(_("This took too long and was stopped"), code="timeout") from error
        raise ApplicationError(str(cause), code="task_failed") from error


def workflow_wait(id: str, *, timeout: float) -> None:
    """Wait until a workflow has ended, however it did. One that is unknown or over takes no time."""

    async def wait() -> None:
        await (await connected()).get_workflow_handle(id).result()

    try:
        waited(wait(), timeout)
    except (RPCError, WorkflowFailureError):
        logger.info("workflow is over", workflow=id)
    except FutureTimeout as error:
        raise ApplicationError(_("This took too long and was stopped"), code="timeout") from error


def workflow_cancel(id: str) -> None:
    async def cancel() -> None:
        await (await connected()).get_workflow_handle(id).cancel()

    try:
        waited(cancel())
    except RPCError:
        logger.info("workflow has already ended", workflow=id)


def workflow_signal(id: str, signal: str, *args: Any) -> None:
    async def send() -> None:
        await (await connected()).get_workflow_handle(id).signal(signal, args=args)

    try:
        waited(send())
    except RPCError as error:
        raise ApplicationError(_("The run has already ended"), code="run_ended") from error


def pool_workers(pool: str) -> list[dict[str, Any]]:
    """The workers that polled a pool in the last minutes. An empty list means that the pool is offline."""

    async def describe() -> list[dict[str, Any]]:
        client = await connected()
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

    return waited(describe(), 10)


def pool_waiting(pool: str) -> int:
    """How many tasks wait for a worker of a pool. Temporal counts them roughly."""

    async def describe() -> int:
        client = await connected()
        queue = TaskQueue(name=pool)
        kinds = (TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY, TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW)
        requests = [
            DescribeTaskQueueRequest(
                namespace=client.namespace, task_queue=queue, task_queue_type=kind, report_stats=True
            )
            for kind in kinds
        ]
        answers = await asyncio.gather(*map(client.workflow_service.describe_task_queue, requests))
        return sum(answer.stats.approximate_backlog_count for answer in answers)

    return waited(describe(), 10)


def schedule_set(
    id: str,
    *,
    workflow: str,
    args: list[Any],
    cron: str | None = None,
    every: timedelta | None = None,
    timezone: str = "UTC",
    paused: bool = False,
    pool: str = DEFAULT,
    fair: str = "",
) -> None:
    """Create a schedule, or change it. It has a cron expression or an interval. A run that is still going skips the
    next one."""
    schedule = Schedule(
        action=ScheduleActionStartWorkflow(workflow, args=args, id=id, task_queue=pool, priority=turn(fair)),
        spec=ScheduleSpec(
            cron_expressions=[cron] if cron else [],
            intervals=[ScheduleIntervalSpec(every=every)] if every else [],
            time_zone_name=timezone,
        ),
        policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP),
        state=ScheduleState(paused=paused),
    )

    async def save() -> None:
        client = await connected()
        try:
            await client.create_schedule(id, schedule)
        except ScheduleAlreadyRunningError:
            await client.get_schedule_handle(id).update(lambda _: ScheduleUpdate(schedule=schedule))

    waited(save())


def schedule_delete(id: str) -> None:
    async def delete() -> None:
        await (await connected()).get_schedule_handle(id).delete()

    try:
        waited(delete())
    except RPCError:
        logger.info("schedule does not exist", schedule=id)


def schedule_list(prefix: str) -> dict[str, datetime | None]:
    """Schedules by id, each with its next time."""

    async def listed() -> dict[str, datetime | None]:
        client, found = await connected(), {}
        async for item in await client.list_schedules():
            if item.id.startswith(prefix) and item.info:
                following = item.info.next_action_times
                found[item.id] = following[0] if following else None
        return found

    return waited(listed())


class DatabaseConnections(Interceptor):
    """Closes stale database connections around each activity, as Django does around each request."""

    def intercept_activity(self, next: ActivityInboundInterceptor) -> ActivityInboundInterceptor:
        class Inbound(ActivityInboundInterceptor):
            async def execute_activity(self, input: ExecuteActivityInput) -> Any:
                function = input.fn

                def wrapped(*args: Any) -> Any:
                    close_old_connections()
                    try:
                        return function(*args)
                    finally:
                        close_old_connections()

                input.fn = wrapped
                return await super().execute_activity(input)

        return Inbound(next)


def collected(module: str, attribute: str) -> list[Any]:
    """Every app's WORKFLOWS, ACTIVITIES or INTERCEPTORS list."""
    return [
        item
        for app in apps.get_app_configs()
        if app.name.startswith("datenstrecke.") and app.module and module_has_submodule(app.module, module)
        for item in getattr(import_module(f"{app.name}.{module}"), attribute)
    ]


async def worker_run(*, pool: str) -> None:
    client = await Client.connect(settings.TEMPORAL_ADDRESS)
    tracing = [interceptor() for interceptor in collected("tracing", "INTERCEPTORS")] if settings.OPENTELEMETRY else []
    # For each run, the sandbox imports the module of the workflow again, and the packages above it first. In `flows`,
    # that would load the plugins again, and with them libraries that cannot be imported twice. Sentry reports the error
    # of a workflow from inside of the sandbox.
    restrictions = SandboxRestrictions.default.with_passthrough_modules("datenstrecke.flows", "sentry_sdk")
    queues = {pool: settings.WORKER_THREADS}
    if pool == INTERACTIVE:
        queues[NOTEBOOKS] = settings.NOTEBOOK_SESSIONS
        queues[GIT] = settings.WORKER_THREADS

    async def serve(queue: str, places: int, executor: ThreadPoolExecutor) -> None:
        await Worker(
            client,
            task_queue=queue,
            workflows=collected("workflows", "WORKFLOWS"),
            activities=collected("activities", "ACTIVITIES"),
            workflow_runner=SandboxedWorkflowRunner(restrictions=restrictions),
            activity_executor=executor,
            max_concurrent_activities=places,
            # The outer one comes first. What the tracing reads needs the database connection as well.
            interceptors=[*tracing, DatabaseConnections()],
            graceful_shutdown_timeout=timedelta(seconds=30),
            # A cancel reaches an activity with the answer to a heartbeat, so heartbeats must not be held back.
            max_heartbeat_throttle_interval=timedelta(seconds=2),
        ).run()

    with ThreadPoolExecutor(sum(queues.values())) as executor:
        await asyncio.gather(*(serve(queue, places, executor) for queue, places in queues.items()))
