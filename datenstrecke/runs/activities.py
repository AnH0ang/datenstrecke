from collections.abc import Callable
from datetime import datetime

from temporalio import activity
from temporalio.exceptions import CancelledError

from datenstrecke.organizations.services import usage
from datenstrecke.projects.models import Project
from datenstrecke.runs.services import (
    approvals,
    lateness,
    nodes,
    remote_checks,
    remote_sync,
    runs,
    snapshots,
    triggers,
    watches,
)
from datenstrecke.runs.services.runs import Step
from datenstrecke.runs.services.watches import Look


def beat() -> None:
    """Say that the activity is alive, and stop it when the run was cancelled."""
    activity.heartbeat()
    if activity.is_cancelled():
        raise CancelledError("cancelled")


@activity.defn
def run_plan(run_id: str) -> list[Step]:
    return runs.run_plan(run_id=run_id, beat=beat)


@activity.defn
def run_fail(run_id: str, error: str) -> None:
    runs.run_fail(run_id=run_id, error=error)


@activity.defn
def node_execute(run_id: str, node: str) -> str:
    return nodes.node_execute(run_id=run_id, node=node, beat=beat)


@activity.defn
def node_fail(run_id: str, node: str, error: str) -> None:
    nodes.node_fail(run_id=run_id, node=node, error=error)


@activity.defn
def approval_apply(run_id: str, node: str) -> str:
    return approvals.approval_apply(run_id=run_id, node=node)


@activity.defn
def run_finish(run_id: str, cancelled: bool) -> str:
    return runs.run_finish(run_id=run_id, cancelled=cancelled)


@activity.defn
def trigger_fire(slug: str, name: str, scheduled_at: str) -> str | None:
    return triggers.trigger_fire(slug=slug, name=name, scheduled_at=datetime.fromisoformat(scheduled_at))


@activity.defn
def trigger_look(slug: str, name: str, now: str) -> Look:
    return watches.trigger_look(slug=slug, name=name, now=datetime.fromisoformat(now), beat=beat)


@activity.defn
def trigger_follow(run_id: str) -> None:
    triggers.trigger_follow(run_id=run_id)


@activity.defn
def lateness_check() -> None:
    lateness.lateness_check()


@activity.defn
def snapshots_collect() -> int:
    usage.storage_measure()
    return sum(snapshots.snapshots_collect(project=project) for project in Project.objects.all())


@activity.defn
def remotes_look() -> None:
    remote_sync.remotes_look()


@activity.defn(name="remote_sync")
def remote_sync_run(project_id: str, again: bool) -> None:
    remote_sync.remote_sync(project_id=project_id, again=again)


@activity.defn
def remote_check(project_id: str, branch: str, commit: str) -> None:
    remote_checks.remote_check(project_id=project_id, branch=branch, commit=commit)


ACTIVITIES: list[Callable] = [
    run_plan,
    run_fail,
    node_execute,
    node_fail,
    approval_apply,
    run_finish,
    trigger_fire,
    trigger_look,
    trigger_follow,
    lateness_check,
    snapshots_collect,
    remotes_look,
    remote_sync_run,
    remote_check,
]
