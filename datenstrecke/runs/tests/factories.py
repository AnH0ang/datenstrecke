import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Pointer, Run, Snapshot
from datenstrecke.users.tests.factories import UserFactory


class RunFactory(DjangoModelFactory):
    class Meta:
        model = Run

    project = factory.SubFactory(ProjectFactory)
    environment = "work"
    commit = "c" * 40
    run_date = factory.LazyFunction(timezone.localdate)
    created_by = factory.SubFactory(UserFactory)


class NodeExecutionFactory(DjangoModelFactory):
    class Meta:
        model = NodeExecution

    run = factory.SubFactory(RunFactory)
    node = factory.Sequence(lambda n: f"step{n}")
    type = "query"
    outputs = factory.LazyAttribute(lambda execution: [f"{execution.node}_out"])
    position = factory.Sequence(int)
    action = NodeExecution.Action.BUILD
    fingerprint = "f1"


class SnapshotFactory(DjangoModelFactory):
    class Meta:
        model = Snapshot

    project = factory.SubFactory(ProjectFactory)
    node = "totals"
    fingerprint = factory.Sequence(lambda n: f"f{n}")
    kind = Snapshot.Kind.TABLE
    environment = "work"
    built_at = factory.LazyFunction(timezone.now)
    manifest = factory.LazyFunction(lambda: {"metrics": {}, "model": None, "output": None})


class PointerFactory(DjangoModelFactory):
    """`PointerFactory(snapshot=…, environment="prod")`"""

    class Meta:
        model = Pointer

    snapshot = factory.SubFactory(SnapshotFactory)
    project = factory.SelfAttribute("snapshot.project")
    node = factory.SelfAttribute("snapshot.node")
    fingerprint = factory.SelfAttribute("snapshot.fingerprint")
    environment = "work"


class CheckResultFactory(DjangoModelFactory):
    class Meta:
        model = CheckResult

    run = factory.SubFactory(RunFactory)
    project = factory.SelfAttribute("run.project")
    environment = factory.SelfAttribute("run.environment")
    node = "totals"
    fingerprint = "f1"
    key = factory.Sequence(lambda n: f"key{n}")
    index = factory.Sequence(int)
    type = "unique"
    label = "unique: kind"
    severity = CheckResult.Severity.ERROR
    status = CheckResult.Status.PASSED


class ApprovalFactory(DjangoModelFactory):
    class Meta:
        model = Approval

    run = factory.SubFactory(RunFactory)
    node = factory.Sequence(lambda n: f"dataset{n}")
    fingerprint = "f1"
