from typing import Any

from django.db.models import Count, Q, QuerySet

from datenstrecke.common.utils import get_object
from datenstrecke.integrations.store import log_read, store_open
from datenstrecke.projects.models import Project
from datenstrecke.runs.filters import RunFilter
from datenstrecke.runs.models import NodeExecution, Run


def run_list(*, project: Project, environment: str, filters: dict[str, Any] | None = None) -> QuerySet[Run]:
    status = NodeExecution.Status
    counted = Count("nodes", filter=~Q(nodes__status__in=[status.INLINED, status.KEPT]))
    done = Count("nodes", filter=Q(nodes__status__in=[status.BUILT, status.REUSED]))
    runs = Run.objects.filter(project=project, environment=environment).select_related("created_by")
    return RunFilter(filters or {}, runs.annotate(node_count=counted, node_done=done)).qs


def run_get(*, project: Project, environment: str, run: str) -> Run:
    """A run of the environment that the caller was authorized for."""
    found = Run.objects.select_related("project", "created_by").prefetch_related(
        "nodes", "check_results", "approvals__decided_by"
    )
    return get_object(found, project=project, environment=environment, id=run)


def run_get_detail(*, project: Project, environment: str, run: str) -> Run:
    """The same with how long each step usually takes, to compare with."""
    found = run_get(project=project, environment=environment, run=run)
    found.usual_durations = durations_usual(project=project, nodes=[item.node for item in found.nodes.all()])
    return found


def durations_usual(*, project: Project, nodes: list[str]) -> dict[str, float]:
    """The duration of the last build of each step, in seconds."""
    built = NodeExecution.objects.filter(
        run__project=project,
        node__in=nodes,
        status=NodeExecution.Status.BUILT,
        finished_at__isnull=False,
        started_at__isnull=False,
    ).order_by("node", "-created_at")
    return {item.node: item.duration or 0 for item in built.distinct("node")}


def log_list(*, run: Run, node: str, after: int) -> tuple[str, int]:
    get_object(run.nodes, node=node)
    return log_read(store_open(run.project.slug), str(run.id), node, after)
