"""A worker of Temporal, which runs the workflows and activities of every app."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from importlib import import_module
from typing import Any

from django.apps import apps
from django.conf import settings
from django.db import close_old_connections
from django.utils.module_loading import module_has_submodule
from temporalio.client import Client
from temporalio.worker import ActivityInboundInterceptor, ExecuteActivityInput, Interceptor, Worker
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions

from datenstrecke.integrations.temporal import GIT, INTERACTIVE, NOTEBOOKS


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
