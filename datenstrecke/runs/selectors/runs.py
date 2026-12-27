from django.db.models import Count, Q, QuerySet
from django.shortcuts import get_object_or_404

from datenstrecke.integrations.store import log_read, store_open
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import NodeExecution, Run


def run_list(
    *, project: Project, environment: str, status: str = "", starter: str = "", node: str = "", trigger: str = ""
) -> QuerySet[Run]:
    runs = Run.objects.filter(project=project, environment=environment).select_related("created_by")
    if status:
        runs = runs.filter(status__in=status.split(","))
    if starter == "trigger":
        runs = runs.exclude(trigger="")
    elif starter == "person":
        runs = runs.filter(trigger="")
    if node:
        # A transform by its name, a dataset by the step that writes it.
        runs = runs.filter(Q(nodes__node=node) | Q(nodes__outputs__contains=[node])).distinct()
    if trigger:
        runs = runs.filter(trigger=trigger)
    counted = Count("nodes", filter=~Q(nodes__status__in=["inlined", "kept"]))
    done = Count("nodes", filter=Q(nodes__status__in=["built", "reused"]))
    return runs.annotate(node_count=counted, node_done=done)


def run_get(*, project: Project, environment: str, run: str) -> Run:
    """A run of the environment that the caller was authorized for."""
    found = Run.objects.select_related("project", "created_by").prefetch_related("nodes", "check_results", "approvals")
    return get_object_or_404(found, project=project, environment=environment, id=run)


def durations_usual(*, project: Project, nodes: list[str]) -> dict[str, float]:
    """The duration of the last build of each step, in seconds."""
    built = NodeExecution.objects.filter(
        run__project=project, node__in=nodes, status="built", finished_at__isnull=False, started_at__isnull=False
    ).order_by("node", "-created_at")
    return {item.node: item.duration or 0 for item in built.distinct("node")}


def log_list(*, run: Run, node: str, after: int) -> tuple[str, int]:
    get_object_or_404(run.nodes, node=node)
    return log_read(store_open(run.project.slug), str(run.id), node, after)
