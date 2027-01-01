from typing import Any

from django.db.models import Count, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.utils.translation import gettext

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import project_list_granted
from datenstrecke.authentication.models import Token
from datenstrecke.common.utils import get_object
from datenstrecke.integrations.store import log_read, store_open
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.filters import RunFilter
from datenstrecke.runs.models import Approval, NodeExecution, Run
from datenstrecke.runs.selectors.alerts import problem_get
from datenstrecke.runs.selectors.approvals import approval_refusal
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


def run_list_own(*, user: User, token: Token | None = None, limit: int = 20) -> QuerySet[Run]:
    """What the user has started in any project: the runs that are going on, then the ones that ended last.

    What a trigger starts belongs to the account of the triggers, so it is not among them.
    """
    prod, dev = (
        project_list_granted(user=user, scope=Scope.RUN_READ, environment=environment, token=token)
        for environment in (PROD, "dev")
    )
    readable = Q(environment=PROD, project__in=prod) | Q(~Q(environment=PROD), project__in=dev)
    runs = Run.objects.filter(readable, created_by=user).select_related("project").defer("plan")
    return runs.order_by(F("finished_at").desc(nulls_first=True), "-created_at")[:limit]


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
    refusal = approval_refusal(run=found, user=user) if waiting else ""
    found.refusal = gettext(refusal) if refusal else ""
    found.problem = problem_get(run=found)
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
    return log_read(store_open(run.project.folder), str(run.id), node, after)
