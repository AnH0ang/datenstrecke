from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from django.db.models import Count, OuterRef, Q, QuerySet, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import projects_readable, scope_granted
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.project import Project as Definition
from datenstrecke.engine.store import metrics_order
from datenstrecke.integrations import temporal
from datenstrecke.integrations.store import log_read, store_open
from datenstrecke.projects.models import MAIN, PROD, Project, branch_of
from datenstrecke.projects.selectors import definition_get
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Pointer, Pool, Run, Snapshot
from datenstrecke.runs.services import schedule_id
from datenstrecke.users.models import User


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
        # A transform by its name, a data node by the step that writes it.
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


def snapshot_current(*, project: Project, environment: str, node: str) -> Snapshot | None:
    pointer = Pointer.objects.select_related("snapshot").filter(project=project, environment=environment, node=node)
    found = pointer.first()
    return found.snapshot if found else None


@dataclass(frozen=True)
class NodeState:
    """What an environment knows about a data node or a transform, without looking at its sources."""

    node: str
    role: str
    """`data` or `transform`."""
    flow: str
    type: str
    """The type of the transform, or of what writes the data node. `input` for a data node that is read."""
    kind: str
    """Of a data node: dataset, model or evaluation."""
    description: str
    transform: str = ""
    """Of a data node: the transform that writes it."""
    outputs: list[str] = field(default_factory=list)
    """Of a transform: the data nodes it writes."""
    connection: str = ""
    """Of an external data node: the connection it lives in."""
    snapshot: Snapshot | None = None
    checks: list[CheckResult] = field(default_factory=list)
    last: NodeExecution | None = None
    history: int = 0

    @property
    def check_status(self) -> str:
        if not self.checks:
            return "none"
        if any(check.status == "failed" and check.severity == "error" for check in self.checks):
            return "failed"
        if any(check.status == "waiting" for check in self.checks):
            return "waiting"
        return "warned" if any(check.status == "failed" for check in self.checks) else "passed"


def checks_latest(*, project: Project, environment: str, node: str = "") -> dict[str, list[CheckResult]]:
    """The results of the newest run of every data node."""
    results = CheckResult.objects.filter(project=project, environment=environment)
    if node:
        results = results.filter(node=node)
    newest = results.filter(node=OuterRef("node")).order_by("-created_at").values("run_id")[:1]
    found: dict[str, list[CheckResult]] = defaultdict(list)
    for result in results.filter(run_id=Subquery(newest)).order_by("node", "index"):
        found[result.node].append(result)
    return found


def executions_latest(*, project: Project, environment: str) -> dict[str, NodeExecution]:
    """The newest execution of every step that did something, or tried to."""
    done = NodeExecution.objects.filter(run__project=project, run__environment=environment).exclude(
        status__in=["kept", "inlined", "skipped", "reused"]
    )
    return {item.node: item for item in done.select_related("run").order_by("node", "-created_at").distinct("node")}


def metrics_of(snapshot: Snapshot) -> dict[str, float]:
    """The metrics of a snapshot, the main one first."""
    return metrics_order(snapshot.manifest["metrics"], (snapshot.manifest["model"] or {}).get("metric", ""))


def node_state_list(*, project: Project, environment: str, definition: Definition | None = None) -> list[NodeState]:
    definition = definition or definition_get(project=project, ref=branch_of(environment))
    pointers = {
        pointer.node: pointer.snapshot
        for pointer in Pointer.objects.filter(project=project, environment=environment).select_related("snapshot")
    }
    checks = checks_latest(project=project, environment=environment)
    last = executions_latest(project=project, environment=environment)
    states = []
    for name, data in definition.data.items():
        snapshot, step = pointers.get(name), definition.step_of(name)
        states.append(
            NodeState(
                node=name,
                role="data",
                flow=definition.file_of(name),
                type=definition.type_of(step),
                kind=snapshot.kind if snapshot else definition.kinds[name],
                description=data.description,
                transform=step if step != name else "",
                connection=data.connection or "",
                snapshot=snapshot,
                checks=checks.get(name, []),
                last=last.get(step),
            )
        )
    for name, section in definition.sections.items():
        if section == "transforms":
            transform = definition.transforms.get(name)
            states.append(
                NodeState(
                    node=name,
                    role="transform",
                    flow=definition.file_of(name),
                    type=transform.type if transform else "",
                    kind="",
                    description=transform.description if transform else "",
                    outputs=definition.outputs(name) if transform else [],
                    last=last.get(name),
                )
            )
    return states


def snapshot_history(*, project: Project, environment: str, node: str) -> QuerySet[Snapshot]:
    """Snapshots that an environment built or pointed at, newest first."""
    used = NodeExecution.objects.filter(run__project=project, run__environment=environment, outputs__contains=[node])
    current = Pointer.objects.filter(project=project, environment=environment, node=node)
    return (
        Snapshot.objects.filter(project=project, node=node)
        .filter(Q(fingerprint__in=used.values("fingerprint")) | Q(fingerprint__in=current.values("fingerprint")))
        .select_related("run")
        .order_by("-built_at")
    )


def check_history(*, project: Project, environment: str, node: str = "", days: int = 30) -> QuerySet[CheckResult]:
    results = CheckResult.objects.filter(
        project=project, environment=environment, created_at__gte=timezone.now() - timedelta(days=days)
    )
    return (results.filter(node=node) if node else results).order_by("created_at")


@dataclass(frozen=True)
class TriggerView:
    name: str
    cron: str
    timezone: str
    build: list[str]
    params: dict[str, Any]
    paused: bool
    next_run_at: datetime | None
    last_run: Run | None


def trigger_list(*, project: Project) -> tuple[list[TriggerView], bool]:
    """Triggers on `main`, and whether their schedules could be read."""
    manifest = definition_get(project=project, ref=MAIN).manifest
    if manifest is None or not manifest.triggers:
        return [], True
    paused = set(project.trigger_states.filter(paused=True).values_list("name", flat=True))
    try:
        following, online = temporal.schedule_list(schedule_id(project)), True
    except ApplicationError:
        following, online = {}, False
    views = []
    for name, trigger in manifest.triggers.items():
        last = Run.objects.filter(project=project, environment=PROD, trigger=name).order_by("-created_at").first()
        views.append(
            TriggerView(
                name=name,
                cron=trigger.cron,
                timezone=trigger.timezone,
                build=list(trigger.build),
                params={key: str(value) for key, value in trigger.params.items()},
                paused=name in paused,
                next_run_at=None if name in paused else following.get(schedule_id(project, name)),
                last_run=last,
            )
        )
    return views, online


@dataclass(frozen=True)
class InboxItem:
    kind: str
    project: str
    environment: str
    run: Run
    node: str
    text: str
    created_at: datetime
    can_decide: bool


def inbox_list(*, user: User) -> list[InboxItem]:
    """Approvals the user may give, and runs that failed in `prod` and have not succeeded since."""
    items = []
    projects = list(projects_readable(user=user))
    waiting = Approval.objects.filter(run__project__in=projects, status="waiting").select_related("run__project")
    for approval in waiting:
        run = approval.run
        granted = scope_granted(
            user=user, scope=Scope.RUN_APPROVE, project=run.project.slug, environment=run.environment
        )
        items.append(
            InboxItem(
                kind="approval",
                project=run.project.slug,
                environment=run.environment,
                run=run,
                node=approval.node,
                text=f"{approval.node} waits for an approval",
                created_at=approval.created_at,
                can_decide=granted,
            )
        )
    for project in projects:
        if not scope_granted(user=user, scope=Scope.RUN_READ, project=project.slug, environment=PROD):
            continue
        last = Run.objects.filter(project=project, environment=PROD, finished_at__isnull=False)
        newest = last.exclude(status="cancelled").order_by("-finished_at").first()
        if newest and newest.status == "failed":
            broken = newest.nodes.filter(status="failed").first()
            check = bool(broken and broken.error.startswith("checks failed"))
            items.append(
                InboxItem(
                    kind="check" if check else "run",
                    project=project.slug,
                    environment=PROD,
                    run=newest,
                    node=broken.node if broken else "",
                    text=(f"{broken.node}: {broken.error}" if broken else newest.error) or "The run failed",
                    created_at=newest.finished_at or newest.created_at,
                    can_decide=False,
                )
            )
    return sorted(items, key=lambda item: item.created_at, reverse=True)


@dataclass(frozen=True)
class ProjectHealth:
    last_run: Run | None
    failing_checks: int
    waiting: int


def project_health(*, project: Project, environment: str = PROD) -> ProjectHealth:
    checks = checks_latest(project=project, environment=environment)
    failing = [c for group in checks.values() for c in group if c.status == "failed" and c.severity == "error"]
    return ProjectHealth(
        last_run=Run.objects.filter(project=project, environment=environment).order_by("-created_at").first(),
        failing_checks=len(failing),
        waiting=Approval.objects.filter(run__project=project, run__environment=environment, status="waiting").count(),
    )


def storage_used(*, project: Project, environment: str) -> int:
    """Bytes of the snapshots that were built first in an environment."""
    return sum(Snapshot.objects.filter(project=project, environment=environment).values_list("size", flat=True))


def pool_list() -> list[dict[str, Any]]:
    found = []
    for pool in Pool.objects.order_by("name"):
        try:
            workers, online = temporal.pool_workers(pool.name), True
        except ApplicationError:
            workers, online = [], False
        running = NodeExecution.objects.filter(status="running", run__status="running").select_related("run")
        steps = [item for item in running if pool_of(item) == pool.name]
        found.append(
            {
                "id": pool.id,
                "name": pool.name,
                "description": pool.description,
                "reachable": online,
                "workers": workers,
                "running": len(steps),
            }
        )
    return found


def pool_of(execution: NodeExecution) -> str:
    steps = (execution.run.plan or {}).get("steps", [])
    return next((step["pool"] for step in steps if step["node"] == execution.node), "default")
