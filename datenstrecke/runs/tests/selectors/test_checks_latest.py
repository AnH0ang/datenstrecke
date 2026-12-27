import pytest

from datenstrecke.runs.models import CheckResult
from datenstrecke.runs.selectors.checks import check_history, checks_latest
from datenstrecke.runs.selectors.health import project_health
from datenstrecke.runs.tests.factories import ApprovalFactory, CheckResultFactory, RunFactory

pytestmark = pytest.mark.django_db


def test_the_newest_run_of_each_dataset_counts():
    first = RunFactory()
    second = RunFactory(project=first.project)
    old = CheckResultFactory(run=first, node="totals", status=CheckResult.Status.FAILED)
    other = CheckResultFactory(run=first, node="orders")
    new = [CheckResultFactory(run=second, node="totals", index=index) for index in (1, 0)]
    values = {"project": first.project, "environment": "work"}
    assert checks_latest(**values) == {"totals": new[::-1], "orders": [other]}
    assert checks_latest(**values, node="orders") == {"orders": [other]}
    assert list(check_history(**values, node="totals")) == [old, *new]


def test_the_health_counts_what_needs_somebody():
    run = RunFactory(environment="prod")
    CheckResultFactory(run=run, status=CheckResult.Status.FAILED)
    CheckResultFactory(run=run, status=CheckResult.Status.FAILED, severity=CheckResult.Severity.WARN)
    ApprovalFactory(run=run)
    health = project_health(project=run.project)
    assert (health.last_run, health.failing_checks, health.waiting) == (run, 1, 1)
    assert project_health(project=run.project, environment="work").last_run is None
