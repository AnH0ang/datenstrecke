from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, is_cancelled_exception

with workflow.unsafe.imports_passed_through():
    from datenstrecke.notebooks import activities


@workflow.defn(name="notebook")
class NotebookWorkflow:
    """One session of a notebook. If the worker is lost, the session says so."""

    @workflow.run
    async def run(self, session_id: str) -> str:
        try:
            return await workflow.execute_activity(
                activities.notebook_serve,
                session_id,
                start_to_close_timeout=timedelta(hours=12),
                heartbeat_timeout=timedelta(seconds=60),
                retry_policy=RetryPolicy(maximum_attempts=1),
                cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
            )
        except ActivityError as error:
            if is_cancelled_exception(error):
                # Somebody has stopped it, and the worker has saved what was changed.
                raise
            reason = f"The worker did not finish: {error.cause or error}"
            await workflow.execute_activity(
                activities.notebook_session_fail,
                args=[session_id, reason],
                start_to_close_timeout=timedelta(minutes=5),
            )
            return "failed"


WORKFLOWS = [NotebookWorkflow]
