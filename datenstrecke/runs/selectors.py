from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from importlib.metadata import version
from typing import Any

from django.conf import settings
from django.db.models import Count, OuterRef, Q, QuerySet, Subquery, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import projects_readable, scope_granted
from datenstrecke.connections.selectors import connection_resolve
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.flow import Trigger
from datenstrecke.engine.plan import Plan
from datenstrecke.engine.project import Project as Definition
from datenstrecke.integrations import temporal
from datenstrecke.integrations.store import log_read, store_open
from datenstrecke.projects.models import MAIN, PROD, Project, branch_of
from datenstrecke.projects.selectors import definition_get
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Pointer, Pool, Run, Snapshot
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


def pointers_get(*, project: Project, environment: str) -> dict[str, str]:
    """Dataset to the fingerprint of its current snapshot."""
    return dict(Pointer.objects.filter(project=project, environment=environment).values_list("node", "fingerprint"))


def payload_get(
    *, project: Project, environment: str, commit: str, **values: Any
) -> tuple[dict[str, Any], dict[str, str]]:
    """The payload of a runtime task and the secrets that go beside it."""
    bindings, secrets = connection_resolve(project=project, environment=environment)
    payload = {
        "project": project.slug,
        "store": settings.DATENSTRECKE_STORE,
        "environment": environment,
        "connections": bindings,
        "current": pointers_get(project=project, environment=environment),
        "tracking_uri": settings.MLFLOW_TRACKING_URI,
        "workspace": project.slug,
        "commit": commit,
        "run_date": timezone.localdate().isoformat(),
        **values,
    }
    return payload, secrets


def snapshot_current(*, project: Project, environment: str, node: str) -> Snapshot | None:
    pointer = Pointer.objects.select_related("snapshot").filter(project=project, environment=environment, node=node)
    found = pointer.first()
    return found.snapshot if found else None


@dataclass(frozen=True)
class NodeState:
    """What an environment knows about a dataset or a transform, without looking at its sources."""

    node: str
    role: str
    """`dataset` or `transform`."""
    flow: str
    type: str
    """The type of the transform, or of what writes the dataset. `input` for a dataset that is read."""
    kind: str
    """Of a dataset: table, model or evaluation."""
    description: str
    transform: str = ""
    """Of a dataset: the transform that writes it."""
    outputs: list[str] = field(default_factory=list)
    """Of a transform: the datasets it writes."""
    connection: str = ""
    """Of an external dataset: the connection it lives in."""
    snapshot: Snapshot | None = None
    checks: list[CheckResult] = field(default_factory=list)
    last: NodeExecution | None = None

    @property
    def check_status(self) -> str:
        if not self.checks:
            return "none"
        if any(check.status == "failed" and check.severity == "error" for check in self.checks):
            return "failed"
        if any(check.status == "waiting" for check in self.checks):
            return "waiting"
        return "warned" if any(check.status == "failed" for check in self.checks) else "passed"

    @property
    def columns(self) -> list[str]:
        output = self.snapshot.manifest.get("output") if self.snapshot else None
        return [column["name"] for column in output["columns"]] if output else []

    @property
    def metrics(self) -> dict[str, float]:
        return self.snapshot.metrics if self.snapshot else {}

    @property
    def version(self) -> str:
        """Of a model."""
        model = self.snapshot.manifest["model"] if self.snapshot else None
        return model["version"] if model else ""

    @property
    def last_status(self) -> str:
        return self.last.status if self.last else ""

    @property
    def last_error(self) -> str:
        return self.last.error if self.last else ""

    @property
    def last_run(self) -> str:
        return str(self.last.run_id) if self.last else ""

    @property
    def last_duration(self) -> float | None:
        return self.last.duration if self.last else None


def checks_latest(*, project: Project, environment: str, node: str = "") -> dict[str, list[CheckResult]]:
    """The results of the newest run of every dataset."""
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


def node_state_list(*, project: Project, environment: str, definition: Definition | None = None) -> list[NodeState]:
    definition = definition or definition_get(project=project, ref=branch_of(environment))
    pointers = {
        pointer.node: pointer.snapshot
        for pointer in Pointer.objects.filter(project=project, environment=environment).select_related("snapshot")
    }
    checks = checks_latest(project=project, environment=environment)
    last = executions_latest(project=project, environment=environment)
    states = []
    for name, dataset in definition.datasets.items():
        snapshot, step = pointers.get(name), definition.step_of(name)
        states.append(
            NodeState(
                node=name,
                role="dataset",
                flow=definition.file_of(name),
                type=definition.type_of(step),
                kind=snapshot.kind if snapshot else definition.kinds[name],
                description=dataset.description,
                transform=step if step != name else "",
                connection=dataset.connection or "",
                snapshot=snapshot,
                checks=checks.get(name, []),
                last=last.get(step),
            )
        )
    for name, entry in definition.entries.items():
        if entry.section == "transforms":
            transform = definition.transforms.get(name)
            states.append(
                NodeState(
                    node=name,
                    role="transform",
                    flow=entry.file,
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


def schedule_id(project: Project, name: str = "") -> str:
    """How the schedule of a trigger is called in Temporal. Without a name, the prefix of all of them."""
    return f"trigger:{project.slug}:{name}"


def triggers_get(*, project: Project) -> dict[str, Trigger]:
    """The triggers in the manifest on `main`."""
    manifest = definition_get(project=project, ref=MAIN).manifest
    return manifest.triggers if manifest else {}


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
    triggers = triggers_get(project=project)
    if not triggers:
        return [], True
    paused = set(project.trigger_states.filter(paused=True).values_list("name", flat=True))
    try:
        following, online = temporal.schedule_list(schedule_id(project)), True
    except ApplicationError:
        following, online = {}, False
    views = []
    for name, trigger in triggers.items():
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
    running = NodeExecution.objects.filter(status="running", run__status="running").select_related("run")
    busy = [Plan.model_validate(item.run.plan).step(item.node).pool for item in running]
    found = []
    for pool in Pool.objects.order_by("name"):
        try:
            workers, online = temporal.pool_workers(pool.name), True
        except ApplicationError:
            workers, online = [], False
        found.append(
            {
                "id": pool.id,
                "name": pool.name,
                "description": pool.description,
                "reachable": online,
                "workers": workers,
                "running": busy.count(pool.name),
            }
        )
    return found


def system_get() -> dict[str, Any]:
    """The version of the installation and what it holds."""
    return {
        "version": version("datenstrecke"),
        "store": settings.DATENSTRECKE_STORE.split("@")[-1],
        "snapshots": Snapshot.objects.count(),
        "bytes": Snapshot.objects.aggregate(bytes=Sum("size", default=0))["bytes"],
        "runs": Run.objects.count(),
    }
