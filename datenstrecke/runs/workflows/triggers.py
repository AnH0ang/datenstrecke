from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy, SearchAttributeKey

from datenstrecke.runs.workflows.builds import BuildWorkflow

with workflow.unsafe.imports_passed_through():
    from datenstrecke.runs import activities

BEAT = timedelta(seconds=30)
SHORT = timedelta(minutes=5)
SCHEDULED = SearchAttributeKey.for_datetime("TemporalScheduledStartTime")
PAUSE = timedelta(minutes=1)
"""Between two looks at files that change. When both see the same, nobody writes any more."""
LOOKS = 10


async def run_walk(run_id: str) -> str:
    """Walk the run of a trigger, and start the triggers that come after it."""
    status = await workflow.execute_child_workflow(BuildWorkflow.run, run_id, id=run_id)
    if status == "succeeded":
        await workflow.execute_activity(activities.trigger_follow, run_id, start_to_close_timeout=SHORT)
    return status


@workflow.defn(name="trigger")
class TriggerWorkflow:
    """Started by a schedule, or with a run that is there already. It lasts as long as its run, so that a slow run
    skips the next one."""

    @workflow.run
    async def run(self, slug: str, name: str, run_id: str | None = None) -> str:
        if run_id is None:
            scheduled = workflow.info().typed_search_attributes.get(SCHEDULED) or workflow.now()
            run_id = await workflow.execute_activity(
                activities.trigger_fire, args=[slug, name, scheduled.isoformat()], start_to_close_timeout=SHORT
            )
        return "nothing" if run_id is None else await run_walk(run_id)


@workflow.defn(name="watch")
class WatchWorkflow:
    """Started by the schedule of a trigger that looks at data. It lasts as long as the run that it starts."""

    @workflow.run
    async def run(self, slug: str, name: str) -> str:
        for _ in range(LOOKS):
            look = await workflow.execute_activity(
                activities.trigger_look,
                args=[slug, name, workflow.now().isoformat()],
                # The first look of a project may install its Python environment.
                start_to_close_timeout=timedelta(minutes=30),
                heartbeat_timeout=BEAT,
                retry_policy=RetryPolicy(maximum_attempts=3),
            )
            if look.run:
                return await run_walk(look.run)
            if not look.again:
                return "nothing"
            await workflow.sleep(PAUSE)
        # The next look of the schedule goes on from here.
        return "changing"
