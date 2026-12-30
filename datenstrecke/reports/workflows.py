from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datenstrecke.reports import activities


@workflow.defn(name="report")
class ReportWorkflow:
    """One report by email. It has a workflow of its own, so that a mail server that is away holds up no run."""

    @workflow.run
    async def run(self, alert_id: str) -> None:
        await workflow.execute_activity(
            activities.report_send,
            alert_id,
            start_to_close_timeout=timedelta(minutes=10),
            # Seven attempts within an hour. The next run tries again after that.
            retry_policy=RetryPolicy(
                initial_interval=timedelta(minutes=1), maximum_interval=timedelta(minutes=30), maximum_attempts=7
            ),
        )


WORKFLOWS = [ReportWorkflow]
