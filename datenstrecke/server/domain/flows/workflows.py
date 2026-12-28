from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datenstrecke.server.domain.flows import activities


@workflow.defn(name="task")
class TaskWorkflow:
    """One question to a project: a check, a plan, a preview, a listing or its tests."""

    @workflow.run
    async def run(self, request: dict[str, Any]) -> dict[str, Any]:
        return await workflow.execute_activity(
            activities.task_execute,
            request,
            start_to_close_timeout=timedelta(minutes=10),
            heartbeat_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(maximum_attempts=1),
        )


WORKFLOWS = [TaskWorkflow]
