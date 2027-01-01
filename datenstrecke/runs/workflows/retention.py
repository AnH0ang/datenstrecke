from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from datenstrecke.runs import activities


@workflow.defn(name="retention")
class RetentionWorkflow:
    @workflow.run
    async def run(self) -> int:
        return await workflow.execute_activity(activities.snapshots_collect, start_to_close_timeout=timedelta(hours=1))
