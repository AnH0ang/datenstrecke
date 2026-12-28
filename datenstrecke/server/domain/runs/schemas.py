from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

import msgspec
from msgspec import Meta

from datenstrecke.server.db.models.check_result import CheckStatus, Severity
from datenstrecke.server.db.models.run import Action, ExecutionStatus, RunStatus
from datenstrecke.server.db.models.snapshot import ApprovalStatus
from datenstrecke.server.domain.explorations.schemas import Column
from datenstrecke.server.domain.projects.schemas import LastRun, Role
from datenstrecke.server.lib.pagination import Page
from datenstrecke.server.lib.schema import Input, Output, Text

CheckSummary = Literal["none", "passed", "warned", "failed", "waiting"]


class CheckResult(Output, kw_only=True):
    """The result of one check on a dataset in one run."""

    node: str
    index: int
    type: str
    label: str
    severity: Severity
    status: CheckStatus
    detail: str
    value: float | None
    fingerprint: str
    run_id: UUID | None = msgspec.field(name="run")
    created_at: datetime


class CheckList(Output):
    current: Annotated[list[CheckResult], Meta(description="Of the newest run of each dataset")]
    history: Annotated[list[CheckResult], Meta(description="Of the last days, oldest first")]


class Snapshot(Output, kw_only=True):
    """One immutable build of a dataset."""

    fingerprint: str
    kind: str
    rows: int | None
    size: int
    commit: str
    environment: str
    run_id: UUID | None = msgspec.field(name="run")
    built_at: datetime
    duration: float


class NodeState(Output):
    """What an environment knows about a dataset or a transform, without looking at its sources."""

    node: str
    role: Role
    flow: str
    type: Annotated[str, Meta(description="Of the transform, or of what writes the dataset")]
    kind: Annotated[str, Meta(description="Of a dataset: table, model or evaluation")]
    description: str
    transform: Annotated[str, Meta(description="Of a dataset: the transform that writes it")] = ""
    outputs: Annotated[list[str], Meta(description="Of a transform: what it writes")] = []
    connection: Annotated[str, Meta(description="Of an external dataset")] = ""
    snapshot: Snapshot | None = None
    check_status: CheckSummary = "none"
    checks: list[CheckResult] = []
    columns: list[str] = []
    metrics: dict[str, float] = {}
    version: Annotated[str, Meta(description="Of a model")] = ""
    last_status: str = ""
    last_error: str = ""
    last_run: str = ""
    last_duration: float | None = None


class NodeList(Output):
    nodes: list[NodeState]


class Place(Output):
    """Where an external dataset lives."""

    connection: str
    target: Annotated[str, Meta(description="The path, the table or `query`")]
    mode: Annotated[str, Meta(description="How a transform writes it")]
    written: Annotated[bool, Meta(description="False for a dataset that is only read")]


class Dataset(Output):
    """One dataset: its current snapshot with statistics, its history, its checks and its lineage."""

    state: NodeState
    columns: list[Column]
    described: Annotated[dict[str, str], Meta(description="Descriptions of columns")]
    history: list[Snapshot]
    check_history: list[CheckResult]
    upstream: Annotated[list[str], Meta(description="Datasets it comes from")]
    downstream: Annotated[list[str], Meta(description="Datasets that come from it")]
    place: Place | None
    target: Annotated[
        str, Meta(description="The label column of a model that is trained on it, directly or further down")
    ]
    report: dict[str, Any] | None


class Run(Output):
    """One execution of a build plan."""

    id: UUID
    environment: str
    commit: str
    targets: list[str]
    params: dict[str, Any]
    run_date: date
    force: bool
    status: RunStatus
    error: str
    trigger: str
    starter: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration: float | None


class RunRow(Run):
    """A run in a list, with how many of its steps are done."""

    node_count: int
    node_done: int


class RunPage(Page, kw_only=True):
    results: list[RunRow]


class Execution(Output):
    """One step of a run."""

    node: Annotated[str, Meta(description="A transform, or a dataset that is read from its connection")]
    type: str
    outputs: Annotated[list[str], Meta(description="The datasets of the step")]
    action: Action
    reason: str
    fingerprint: str
    needs: list[str]
    status: ExecutionStatus
    attempts: int
    rows: int | None
    peak_memory: int | None
    error: str
    started_at: datetime | None
    finished_at: datetime | None
    duration: float | None


class Approval(Output, kw_only=True):
    """A decision of a person about a new snapshot."""

    node: str
    status: ApprovalStatus
    comment: str
    decider: str = msgspec.field(name="decided_by")
    decided_at: datetime | None
    created_at: datetime


class RunDetail(Run):
    nodes: list[Execution]
    checks: list[CheckResult]
    approvals: list[Approval]
    usual_durations: Annotated[dict[str, float], Meta(description="By step, the seconds that its last build took")]


class RunInput(Input):
    targets: list[str] = []
    include: Annotated[list[str], Meta(description="What is otherwise run only on request")] = []
    force: bool = False
    params: dict[str, Any] = {}
    run_date: date | None = None


class Log(Output):
    text: str
    cursor: int


class ApprovalInput(Input):
    approve: bool
    comment: Annotated[str, Meta(max_length=2000)] = ""


class ApprovalDecided(Output):
    node: str
    status: ApprovalStatus


class PublishInput(Input):
    branch: Text
    build: Annotated[bool, Meta(description="Build prod afterwards")] = False


class Published(Output):
    commit: str
    run: UUID | None


class InboxItem(Output):
    """Something that waits for a person."""

    kind: Literal["approval", "run", "check"]
    project: str
    environment: str
    run: UUID
    node: str
    text: str
    created_at: datetime
    can_decide: bool


class Inbox(Output):
    items: list[InboxItem]


class Worker(Output):
    identity: str
    seen_at: str


class Pool(Output):
    """A named group of workers that transforms can be routed to."""

    id: UUID
    name: str
    description: str
    reachable: bool
    workers: list[Worker]
    running: int


class PoolList(Output):
    pools: list[Pool]


class PoolInput(Input):
    name: Annotated[str, Meta(max_length=64, pattern=r"^\s*[a-z][a-z0-9_-]*\s*$")]
    description: Annotated[str, Meta(max_length=200)] = ""


class PoolText(Output):
    name: str
    description: str


class System(Output):
    version: str
    store: str
    snapshots: int
    bytes: int
    runs: int


class Trigger(Output):
    name: str
    cron: str
    timezone: str
    build: list[str]
    params: dict[str, str]
    paused: bool
    next_run_at: datetime | None
    last_run: LastRun | None


class TriggerList(Output):
    triggers: list[Trigger]
    online: Annotated[bool, Meta(description="Whether the scheduler could be reached")]


class TriggerPause(Input):
    paused: bool


class TriggerPaused(Output):
    name: str
    paused: bool
