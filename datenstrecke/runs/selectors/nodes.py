from dataclasses import dataclass, field
from datetime import datetime

from django.utils import timezone

from datenstrecke.catalog.selectors.sharing import shared_snapshots
from datenstrecke.core.durations import duration_parse
from datenstrecke.flows.project import Project as Definition
from datenstrecke.projects.models import PROD, Project, branch_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.models import CheckResult, NodeExecution, Pointer, Snapshot
from datenstrecke.runs.selectors.checks import checks_latest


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
    owner: str = ""
    tags: list[str] = field(default_factory=list)
    trust: str = ""
    """Of a dataset: `certified`, `deprecated` or nothing."""
    instead: str = ""
    """Of a deprecated dataset: the one to use in its place."""
    max_age: str = ""
    """Of a dataset: how old its snapshot in `prod` may get, such as `26h`."""
    outdated: bool = False
    """Of a dataset in `prod`: its snapshot is older than that. Nothing is promised about a branch."""
    transform: str = ""
    """Of a dataset: the transform that writes it."""
    outputs: list[str] = field(default_factory=list)
    """Of a transform: the datasets it writes."""
    connection: str = ""
    """Of an external dataset: the connection it lives in."""
    dataset: str = ""
    """Of a dataset that another project shares: that one, as `PROJECT/DATASET`."""
    shared_with: list[str] = field(default_factory=list)
    """Of a dataset: the projects that may read it. A star stands for every one."""
    snapshot: Snapshot | None = None
    origin: Snapshot | None = None
    """Of a dataset that is read from another project in place: the snapshot of that project."""
    checks: list[CheckResult] = field(default_factory=list)
    last: NodeExecution | None = None

    @property
    def check_status(self) -> str:
        if not self.checks:
            return "none"
        if any(check.blocks for check in self.checks):
            return "failed"
        if any(check.status == CheckResult.Status.WAITING for check in self.checks):
            return "waiting"
        return "warned" if any(check.status == CheckResult.Status.FAILED for check in self.checks) else "passed"

    @property
    def columns(self) -> list[str]:
        shown = self.snapshot or self.origin
        output = shown.manifest.get("output") if shown else None
        return [column["name"] for column in output["columns"]] if output else []

    @property
    def built_at(self) -> datetime | None:
        """How old its rows are, wherever they were built."""
        shown = self.snapshot or self.origin
        return shown.built_at if shown else None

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


def executions_latest(*, project: Project, environment: str) -> dict[str, NodeExecution]:
    """The newest execution of every step that did something, or tried to."""
    done = NodeExecution.objects.filter(run__project=project, run__environment=environment).exclude(
        status__in=NodeExecution.IDLE
    )
    return {item.node: item for item in done.order_by("node", "-created_at").distinct("node")}


def node_state_list(
    *, project: Project, environment: str, definition: Definition | None = None, now: datetime | None = None
) -> list[NodeState]:
    now = now or timezone.now()
    definition = definition or definition_get(project=project, ref=branch_of(environment))
    pointers = {
        pointer.node: pointer.snapshot
        for pointer in Pointer.objects.filter(project=project, environment=environment).select_related("snapshot")
    }
    checks = checks_latest(project=project, environment=environment)
    last = executions_latest(project=project, environment=environment)
    foreign = {dataset.dataset for dataset in definition.datasets.values() if dataset.dataset}
    origins = shared_snapshots(project=project, paths=foreign)
    states = []
    for name, dataset in definition.datasets.items():
        snapshot, step = pointers.get(name), definition.step_of(name)
        origin = None if definition.stored(name) else origins.get(dataset.dataset or "")
        shown = snapshot or origin
        promised = dataset.max_age if environment == PROD else None
        states.append(
            NodeState(
                node=name,
                role="dataset",
                flow=definition.file_of(name),
                type=definition.type_of(step),
                kind=snapshot.kind if snapshot else definition.kinds[name],
                description=dataset.description,
                owner=dataset.owner,
                tags=dataset.tags,
                trust=dataset.trust or "",
                instead=dataset.instead or "",
                max_age=dataset.max_age or "",
                outdated=bool(promised and shown and now - shown.built_at > duration_parse(promised)),
                transform=step if step != name else "",
                connection=dataset.connection or "",
                dataset=dataset.dataset or "",
                shared_with=dataset.shared_names,
                snapshot=snapshot,
                origin=origin,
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
