from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datenstrecke.releases import activities


@workflow.defn(name="release")
class ReleaseWorkflow:
    @workflow.run
    async def run(self) -> None:
        # The next one comes tomorrow.
        once = RetryPolicy(maximum_attempts=1)
        limit = timedelta(minutes=1)
        await workflow.execute_activity(activities.release_check, start_to_close_timeout=limit, retry_policy=once)


WORKFLOWS = [ReleaseWorkflow]
