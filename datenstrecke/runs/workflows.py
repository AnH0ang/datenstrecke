import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy, SearchAttributeKey
from temporalio.exceptions import ActivityError, is_cancelled_exception

with workflow.unsafe.imports_passed_through():
    from datenstrecke.runs import activities
    from datenstrecke.runs.services.runs import Step

BEAT = timedelta(seconds=30)
SHORT = timedelta(minutes=5)
WAIT = workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED
SCHEDULED = SearchAttributeKey.for_datetime("TemporalScheduledStartTime")


@workflow.defn(name="build")
class BuildWorkflow:
    """Walks a finished plan in dependency order. Everything else happens in activities."""

    def __init__(self) -> None:
        self.decided: set[str] = set()
        self.patient = True

    @workflow.signal
    def decide(self, node: str) -> None:
        self.decided.add(node)

    @workflow.run
    async def run(self, run_id: str) -> str:
        # False for a build that began before a cancelled run waited for its activities. Temporal replays the history
        # of such a build with this code, which then has to do what it did at that time.
        self.patient = workflow.patched("wait-for-activities")
        cancelled = False
        try:
            await self.build(run_id)
        except BaseException as error:
            if not is_cancelled_exception(error):
                raise
            cancelled = True
        finish = workflow.start_activity(activities.run_finish, args=[run_id, cancelled], start_to_close_timeout=SHORT)
        try:
            return await asyncio.shield(finish)
        except asyncio.CancelledError:
            # The cancel came after the work had ended. Temporal would drop an activity that no worker has begun yet.
            return await finish

    async def activity_run(self, activity: Callable, *args: Any, **options: Any) -> Any:
        """Wait for the end of an activity, also after a cancel. Whatever it answers then, nothing may follow."""
        if self.patient:
            options["cancellation_type"] = WAIT
        try:
            return await workflow.execute_activity(activity, args=args, **options)
        finally:
            if self.patient and workflow.cancellation_reason() is not None:
                raise asyncio.CancelledError

    async def build(self, run_id: str) -> None:
        try:
            # The first plan of a project may install its Python environment.
            steps = await self.activity_run(
                activities.run_plan,
                run_id,
                start_to_close_timeout=timedelta(minutes=30),
                heartbeat_timeout=BEAT,
                retry_policy=RetryPolicy(maximum_attempts=3),
            )
        except ActivityError as error:
            if is_cancelled_exception(error):
                raise
            reason = str(error.cause or error)
            await self.activity_run(activities.run_fail, run_id, reason, start_to_close_timeout=SHORT)
        else:
            await self.walk(run_id, steps)

    async def walk(self, run_id: str, steps: list[Step]) -> None:
        results: dict[str, asyncio.Task[bool]] = {}

        async def step_run(step: Step) -> bool:
            upstream = await asyncio.gather(*(results[need] for need in step.needs))
            return all(upstream) and await self.node_run(run_id, step)

        for step in steps:
            results[step.node] = asyncio.create_task(step_run(step))
        if self.patient:
            # Without this, the first step that a cancel stops would end the wait for the others.
            await asyncio.gather(*results.values(), return_exceptions=True)
        await asyncio.gather(*results.values())

    async def node_run(self, run_id: str, step: Step) -> bool:
        outcome = await self.node_execute(run_id, step)
        while outcome == "waiting":
            # No worker is held while a person decides. A step waits for every dataset that needs a decision.
            await workflow.wait_condition(lambda: step.node in self.decided)
            self.decided.discard(step.node)
            outcome = await self.activity_run(
                activities.approval_apply, run_id, step.node, start_to_close_timeout=SHORT
            )
            if outcome == "approved":
                outcome = await self.node_execute(run_id, step)
        return outcome == "good"

    async def node_execute(self, run_id: str, step: Step) -> str:
        """Run a step, once its organisation has a place for it. No worker is held until then."""
        pause = 2
        while (outcome := await self.node_try(run_id, step)) == "busy":
            await workflow.sleep(timedelta(seconds=pause))
            # A long wait should not fill the history of the workflow.
            pause = min(pause * 2, 60)
        return outcome

    async def node_try(self, run_id: str, step: Step) -> str:
        try:
            return await self.activity_run(
                activities.node_execute,
                run_id,
                step.node,
                task_queue=step.pool,
                start_to_close_timeout=timedelta(seconds=step.timeout),
                heartbeat_timeout=BEAT,
                retry_policy=RetryPolicy(maximum_attempts=step.retries + 1),
                cancellation_type=WAIT,
            )
        except ActivityError as error:
            if is_cancelled_exception(error):
                raise
            reason = str(error.cause or error)
            await self.activity_run(activities.node_fail, run_id, step.node, reason, start_to_close_timeout=SHORT)
            return "failed"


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


PAUSE = timedelta(minutes=1)
"""Between two looks at files that change. When both see the same, nobody writes any more."""
LOOKS = 10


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


@workflow.defn(name="lateness")
class LatenessWorkflow:
    @workflow.run
    async def run(self) -> None:
        # The next one comes in a few minutes.
        once = RetryPolicy(maximum_attempts=1)
        await workflow.execute_activity(activities.lateness_check, start_to_close_timeout=SHORT, retry_policy=once)


@workflow.defn(name="retention")
class RetentionWorkflow:
    @workflow.run
    async def run(self) -> int:
        return await workflow.execute_activity(activities.snapshots_collect, start_to_close_timeout=timedelta(hours=1))


@workflow.defn(name="remotes")
class RemotesWorkflow:
    """Looks for new commits on the git hosts."""

    @workflow.run
    async def run(self) -> None:
        # The next one comes in a few minutes.
        once = RetryPolicy(maximum_attempts=1)
        await workflow.execute_activity(activities.remotes_look, start_to_close_timeout=SHORT, retry_policy=once)


@workflow.defn(name="remote_sync")
class RemoteSyncWorkflow:
    """There is one id for each project, so Temporal never runs two of them for the same project."""

    @workflow.run
    async def run(self, project_id: str, again: bool) -> None:
        once = RetryPolicy(maximum_attempts=1)
        await workflow.execute_activity(
            activities.remote_sync_run,
            args=[project_id, again],
            # `main` of the git host is checked first, which may install the Python environment of the project.
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=once,
        )


@workflow.defn(name="remote_check")
class RemoteCheckWorkflow:
    @workflow.run
    async def run(self, project_id: str, branch: str, commit: str) -> None:
        await workflow.execute_activity(
            activities.remote_check,
            args=[project_id, branch, commit],
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=RetryPolicy(maximum_attempts=3, initial_interval=timedelta(seconds=20)),
        )


WORKFLOWS = [
    BuildWorkflow,
    TriggerWorkflow,
    WatchWorkflow,
    LatenessWorkflow,
    RetentionWorkflow,
    RemotesWorkflow,
    RemoteSyncWorkflow,
    RemoteCheckWorkflow,
]
