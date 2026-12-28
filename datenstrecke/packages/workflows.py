from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from datenstrecke.packages import activities


@workflow.defn(name="packages")
class PackagesWorkflow:
    """One change of the packages of a project. If the worker is lost, the change says so."""

    @workflow.run
    async def run(self, change_id: str) -> str:
        try:
            return await workflow.execute_activity(
                activities.package_change_execute,
                change_id,
                start_to_close_timeout=timedelta(minutes=30),
                heartbeat_timeout=timedelta(seconds=60),
                retry_policy=RetryPolicy(maximum_attempts=1),
            )
        except ActivityError as error:
            reason = f"The worker did not finish: {error.cause or error}"
            await workflow.execute_activity(
                activities.package_change_fail,
                args=[change_id, reason],
                start_to_close_timeout=timedelta(minutes=5),
            )
            return "failed"


WORKFLOWS = [PackagesWorkflow]
