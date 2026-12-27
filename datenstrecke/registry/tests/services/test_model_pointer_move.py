import pytest

from datenstrecke.access.models import AuditEntry
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.registry.services.pointers import model_pointer_move
from datenstrecke.registry.tests.factories import ModelFactory
from datenstrecke.runs.models import CheckResult, Pointer
from datenstrecke.runs.tests.factories import CheckResultFactory, RunFactory
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def checked(snapshot, status, severity=CheckResult.Severity.ERROR, key="drift"):
    run = RunFactory(project=snapshot.project, environment="prod")
    return CheckResultFactory(
        run=run, node=snapshot.node, fingerprint=snapshot.fingerprint, status=status, severity=severity, key=key
    )


def test_a_version_is_promoted_and_audited():
    snapshot, actor = ModelFactory(), UserFactory()
    pointer = model_pointer_move(project=snapshot.project, environment="prod", snapshot=snapshot, actor=actor)
    assert (pointer.snapshot, pointer.moved_by) == (snapshot, actor)
    entry = AuditEntry.objects.get(operation="pointer_move")
    assert (entry.environment, entry.target) == ("prod", f"churn_model@{snapshot.fingerprint}")


def test_a_failed_check_holds_a_version_back():
    snapshot = ModelFactory()
    values = {"project": snapshot.project, "snapshot": snapshot, "actor": UserFactory()}
    checked(snapshot, CheckResult.Status.FAILED)
    with pytest.raises(ApplicationError, match="failed a check in prod"):
        model_pointer_move(environment="prod", **values)
    assert not Pointer.objects.exists()
    assert model_pointer_move(environment="work", **values)


def test_a_warning_and_an_old_failure_do_not():
    snapshot = ModelFactory()
    checked(snapshot, CheckResult.Status.FAILED)
    checked(snapshot, CheckResult.Status.PASSED)
    checked(snapshot, CheckResult.Status.FAILED, severity=CheckResult.Severity.WARN, key="rows")
    assert model_pointer_move(project=snapshot.project, environment="prod", snapshot=snapshot, actor=UserFactory())
