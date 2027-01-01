import uuid
from datetime import datetime

from django.core.validators import RegexValidator
from django.db import models

from datenstrecke.common.models import BaseModel
from datenstrecke.learning.metrics import metrics_sort
from datenstrecke.projects.models import Project
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.snapshots.statistics import ColumnStats
from datenstrecke.users.models import User


class BaseTimed:
    """What starts and finishes."""

    started_at: datetime | None
    finished_at: datetime | None

    @property
    def duration(self) -> float | None:
        if not self.started_at or not self.finished_at:
            return None
        return (self.finished_at - self.started_at).total_seconds()


class Run(BaseTimed, BaseModel):
    """One execution of a build plan."""

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"
        CANCELLED = "cancelled"

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    project_id: uuid.UUID
    usual_durations: dict[str, float]
    """By step, in seconds. Only `run_get_detail` sets it."""
    created_by_id: uuid.UUID
    token_maker_id: uuid.UUID | None
    refusal: str
    """Why the reader may not decide its approvals. Only `run_get_detail` sets it."""
    problem: "Alert | None"
    """What is wrong as long as its build goes on failing. Only `run_get_detail` sets it."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="runs")
    environment = models.CharField(max_length=128)
    commit = models.CharField(max_length=40)
    targets = models.JSONField(default=list, blank=True)
    """Datasets, transforms or flows. Empty means every step that is not run only on request."""
    params = models.JSONField(default=dict, blank=True)
    run_date = models.DateField()
    force = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status, default=Status.QUEUED)
    error = models.CharField(max_length=1000, blank=True)
    trigger = models.CharField(max_length=64, blank=True)
    plan = models.JSONField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    token_maker = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """The person who made the token of the service account that started it."""

    class Meta:
        indexes = [models.Index(fields=["project", "environment", "-created_at"])]

    @property
    def needs_other(self) -> bool:
        return bool(self.refusal)


class NodeExecution(BaseTimed, BaseModel):
    """One step in one run: a transform with the datasets it writes, or a dataset that is read."""

    run_id: uuid.UUID

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        WAITING = "waiting"
        BUILT = "built"
        REUSED = "reused"
        KEPT = "kept"
        INLINED = "inlined"
        FAILED = "failed"
        SKIPPED = "skipped"

    IDLE = (Status.KEPT, Status.INLINED, Status.SKIPPED, Status.REUSED)
    """Nothing was computed."""

    class Action(models.TextChoices):
        BUILD = "build"
        REUSE = "reuse"
        INLINE = "inline"
        KEEP = "keep"

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="nodes")
    node = models.CharField(max_length=128)
    type = models.CharField(max_length=32)
    outputs = models.JSONField(default=list, blank=True)
    """The datasets of the step."""
    position = models.PositiveIntegerField()
    action = models.CharField(max_length=16, choices=Action)
    reason = models.CharField(max_length=1000, blank=True)
    fingerprint = models.CharField(max_length=32, blank=True)
    needs = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=16, choices=Status, default=Status.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    rows = models.BigIntegerField(null=True, blank=True)
    peak_memory = models.BigIntegerField(null=True, blank=True)
    error = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["run", "node"], name="execution_node")]


class Snapshot(BaseModel):
    """One immutable build of a dataset. The rows are in the store, this is what lists need."""

    class Kind(models.TextChoices):
        TABLE = "table"
        MODEL = "model"
        EVALUATION = "evaluation"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="snapshots")
    node = models.CharField(max_length=128)
    fingerprint = models.CharField(max_length=32)
    kind = models.CharField(max_length=16, choices=Kind)
    rows = models.BigIntegerField(null=True, blank=True)
    size = models.BigIntegerField(default=0)
    commit = models.CharField(max_length=40, blank=True)
    environment = models.CharField(max_length=128)
    """Where it was built first."""
    run = models.ForeignKey(Run, null=True, blank=True, on_delete=models.SET_NULL, related_name="snapshots")
    built_at = models.DateTimeField()
    manifest = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "node", "fingerprint"], name="snapshot_key")]

    @property
    def duration(self) -> float:
        return self.manifest.get("duration", 0)

    @property
    def columns(self) -> list[ColumnStats]:
        """The columns with their statistics. A model has none."""
        output = Manifest.model_validate(self.manifest).output
        return output.columns if output else []

    @property
    def metrics(self) -> dict[str, float]:
        """The main metric first."""
        return metrics_sort(self.manifest["metrics"], (self.manifest["model"] or {}).get("metric", ""))


class CheckResult(BaseModel):
    """The result of one check on one snapshot of a dataset in one run."""

    run_id: uuid.UUID | None

    class Severity(models.TextChoices):
        ERROR = "error"
        WARN = "warn"

    class Status(models.TextChoices):
        PASSED = "passed"
        FAILED = "failed"
        WAITING = "waiting"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="check_results")
    environment = models.CharField(max_length=128)
    node = models.CharField(max_length=128)
    fingerprint = models.CharField(max_length=32)
    run = models.ForeignKey(Run, null=True, blank=True, on_delete=models.SET_NULL, related_name="check_results")
    key = models.CharField(max_length=32)
    index = models.PositiveIntegerField()
    type = models.CharField(max_length=32)
    label = models.CharField(max_length=500)
    severity = models.CharField(max_length=8, choices=Severity)
    status = models.CharField(max_length=8, choices=Status)
    detail = models.CharField(max_length=500, blank=True)
    value = models.FloatField(null=True, blank=True)
    bounds = models.JSONField(default=dict, blank=True)
    """What the value was compared with: `min`, `max`, `warn_min` and `warn_max`. Empty for results from before."""

    class Meta:
        indexes = [models.Index(fields=["project", "environment", "node", "-created_at"])]

    @property
    def blocks(self) -> bool:
        """Whether the pointer stays where it is because of this result."""
        return self.status == self.Status.FAILED and self.severity == self.Severity.ERROR


class Pointer(BaseModel):
    """The current snapshot of a dataset in one environment."""

    snapshot_id: uuid.UUID

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="pointers")
    environment = models.CharField(max_length=128)
    node = models.CharField(max_length=128)
    fingerprint = models.CharField(max_length=32)
    snapshot = models.ForeignKey(Snapshot, on_delete=models.RESTRICT, related_name="pointers")
    moved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "environment", "node"], name="pointer_key")]


class Approval(BaseModel):
    """A snapshot of a dataset that waits for a person."""

    class Status(models.TextChoices):
        WAITING = "waiting"
        APPROVED = "approved"
        REJECTED = "rejected"
        EXPIRED = "expired"

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="approvals")
    node = models.CharField(max_length=128)
    fingerprint = models.CharField(max_length=32)
    status = models.CharField(max_length=16, choices=Status, default=Status.WAITING)
    comment = models.TextField(blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "node"], name="approval_node")]

    @property
    def approved(self) -> bool:
        return self.status == self.Status.APPROVED

    @property
    def decider(self) -> str:
        return self.decided_by.label if self.decided_by else ""


class TriggerState(BaseModel):
    """What the server knows about a trigger. The trigger itself is in the manifest."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="trigger_states")
    name = models.CharField(max_length=64)
    paused = models.BooleanField(default=False)
    due_at = models.DateTimeField(null=True, blank=True)
    """The next time in its schedule, as of the last time that somebody looked."""
    fired_at = models.DateTimeField(null=True, blank=True)
    """The time in its schedule that it last did its work for. For a watch, that is a look at the data."""
    watched = models.CharField(max_length=32, blank=True)
    """The definition of the watch that `seen` belongs to."""
    seen = models.CharField(max_length=32, blank=True)
    """The state of the data when it last started a run, or when it looked for the first time."""
    candidate = models.CharField(max_length=32, blank=True)
    """A newer state that was seen once. A file that is still being written looks different the next time."""
    error = models.CharField(max_length=500, blank=True)
    """Why it could not look at its data, or start a run, the last time."""

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="trigger_state_name")]


class TriggerWebhook(BaseModel):
    """The address that starts a trigger from outside. Its secret is shown once and stored as a hash."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="trigger_webhooks")
    name = models.CharField(max_length=64)
    """The trigger."""
    digest = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="trigger_webhook_name")]


class Alert(BaseModel):
    """Something in `prod` that is wrong and not over yet. While it lasts, no channel hears of it twice."""

    project_id: uuid.UUID
    assignee_id: uuid.UUID | None

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="alerts")
    event = models.CharField(max_length=32)
    subject = models.CharField(max_length=300)
    """What it is about: a build, a check, a run, a trigger, a dataset or a report, depending on the event."""
    told = models.JSONField(default=list, blank=True)
    """The names of the channels that took the message."""
    run = models.ForeignKey(Run, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """The last run that failed, for a build that goes on failing."""
    assignee = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """Who looks after it. It stays theirs when the build fails once more, and ends with the alert."""

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "event", "subject"], name="alert_subject")]


class Pool(BaseModel):
    """A named group of workers that transforms can be routed to."""

    name = models.CharField(
        max_length=64, unique=True, validators=[RegexValidator(r"^[a-z][a-z0-9_-]*$", "Use lower-case letters")]
    )
    description = models.CharField(max_length=200, blank=True)
