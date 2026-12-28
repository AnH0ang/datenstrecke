from typing import Any

from django.db.models import Count, OuterRef, QuerySet, Subquery
from django.db.models.functions import Coalesce

from datenstrecke.common.utils import get_object
from datenstrecke.integrations.store import log_read, store_open
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.filters import RunFilter
from datenstrecke.runs.models import Approval, NodeExecution, Run
from datenstrecke.runs.selectors.approvals import approval_needs_other
from datenstrecke.users.models import User


def run_list(*, project: Project, environment: str, filters: dict[str, Any] | None = None) -> QuerySet[Run]:
    """Runs with the number of their steps, which is counted only for the runs of the page that is asked for."""
    status = NodeExecution.Status
    steps = NodeExecution.objects.filter(run=OuterRef("id")).order_by().values("run")
    counted = steps.exclude(status__in=[status.INLINED, status.KEPT]).annotate(count=Count("id")).values("count")
    done = steps.filter(status__in=[status.BUILT, status.REUSED]).annotate(count=Count("id")).values("count")
    runs = Run.objects.filter(project=project, environment=environment).select_related("created_by").defer("plan")
    counts = {"node_count": Coalesce(Subquery(counted), 0), "node_done": Coalesce(Subquery(done), 0)}
    return RunFilter(filters or {}, runs.annotate(**counts)).qs


def run_get(*, project: Project, environment: str, run: str) -> Run:
    """A run of the environment that the caller was authorized for."""
    found = Run.objects.select_related("project", "created_by").defer("plan")
    related = found.prefetch_related("nodes", "check_results", "approvals__decided_by")
    return get_object(related, project=project, environment=environment, id=run)


def run_get_detail(*, project: Project, environment: str, run: str, user: User) -> Run:
    """The same with how long each step usually takes, to compare with, and whether the user may decide."""
    found = run_get(project=project, environment=environment, run=run)
    nodes = [item.node for item in found.nodes.all()]
    found.usual_durations = durations_usual(project=project, nodes=nodes, environment=environment)
    waiting = any(approval.status == Approval.Status.WAITING for approval in found.approvals.all())
    found.needs_other = waiting and approval_needs_other(run=found, user=user)
    return found


def durations_usual(*, project: Project, nodes: list[str], environment: str) -> dict[str, float]:
    """The duration of the last build of each step, in seconds. A branch that has not built a step yet takes `prod`."""
    durations: dict[str, float] = {}
    for place in dict.fromkeys([PROD, environment]):
        durations |= durations_last(project=project, nodes=nodes, environment=place)
    return durations


def durations_last(*, project: Project, nodes: list[str], environment: str) -> dict[str, float]:
    built = NodeExecution.objects.filter(
        run__environment=environment,
        run__project=project,
        node__in=nodes,
        status=NodeExecution.Status.BUILT,
        finished_at__isnull=False,
        started_at__isnull=False,
    ).order_by("node", "-created_at")
    times = built.distinct("node").values_list("node", "started_at", "finished_at")
    return {node: (finished - started).total_seconds() for node, started, finished in times}


def log_list(*, run: Run, node: str, after: int) -> tuple[str, int]:
    get_object(run.nodes, node=node)
    return log_read(store_open(run.project.slug), str(run.id), node, after)
