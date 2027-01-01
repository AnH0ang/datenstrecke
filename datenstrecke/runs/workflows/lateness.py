from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datenstrecke.runs import activities

SHORT = timedelta(minutes=5)


@workflow.defn(name="lateness")
class LatenessWorkflow:
    @workflow.run
    async def run(self) -> None:
        # The next one comes in a few minutes.
        once = RetryPolicy(maximum_attempts=1)
        await workflow.execute_activity(activities.lateness_check, start_to_close_timeout=SHORT, retry_policy=once)
