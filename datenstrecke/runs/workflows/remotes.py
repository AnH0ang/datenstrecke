from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datenstrecke.runs import activities

SHORT = timedelta(minutes=5)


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
