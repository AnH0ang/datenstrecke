from collections.abc import Callable
from datetime import datetime

from temporalio import activity
from temporalio.exceptions import CancelledError

from datenstrecke.projects.models import Project
from datenstrecke.runs import approvals, services, triggers, upkeep
from datenstrecke.runs.services import Step


def beat() -> None:
    """Say that the activity is alive, and stop it when the run was cancelled."""
    activity.heartbeat()
    if activity.is_cancelled():
        raise CancelledError("cancelled")


@activity.defn
def run_plan(run_id: str) -> list[Step]:
    return services.run_plan(run_id=run_id, beat=beat)


@activity.defn
def node_execute(run_id: str, node: str) -> str:
    return services.node_execute(run_id=run_id, node=node, beat=beat)


@activity.defn
def node_fail(run_id: str, node: str, error: str) -> None:
    services.node_fail(run_id=run_id, node=node, error=error)


@activity.defn
def approval_apply(run_id: str, node: str) -> str:
    return approvals.approval_apply(run_id=run_id, node=node)


@activity.defn
def run_finish(run_id: str, cancelled: bool) -> str:
    return services.run_finish(run_id=run_id, cancelled=cancelled)


@activity.defn
def trigger_fire(slug: str, name: str, scheduled_at: str) -> str | None:
    return triggers.trigger_fire(slug=slug, name=name, scheduled_at=datetime.fromisoformat(scheduled_at))


@activity.defn
def snapshots_collect() -> int:
    return sum(upkeep.snapshots_collect(project=project) for project in Project.objects.all())


ACTIVITIES: list[Callable] = [
    run_plan,
    node_execute,
    node_fail,
    approval_apply,
    run_finish,
    trigger_fire,
    snapshots_collect,
]
