from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datenstrecke.server.domain.notebooks import activities


@workflow.defn(name="notebook")
class NotebookWorkflow:
    @workflow.run
    async def run(self, session_id: str) -> str:
        return await workflow.execute_activity(
            activities.notebook_serve,
            session_id,
            start_to_close_timeout=timedelta(hours=12),
            heartbeat_timeout=timedelta(seconds=60),
            retry_policy=RetryPolicy(maximum_attempts=1),
            cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
        )


WORKFLOWS = [NotebookWorkflow]
