from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.runs.models import Approval, NodeExecution
from datenstrecke.runs.selectors.runs import run_get, run_get_detail
from datenstrecke.runs.tests.factories import ApprovalFactory, NodeExecutionFactory, RunFactory
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_a_run_belongs_to_its_environment():
    run = RunFactory(environment="prod")
    assert run_get(project=run.project, environment="prod", run=run.id) == run
    with pytest.raises(NotFoundError):
        run_get(project=run.project, environment="work", run=run.id)


@pytest.mark.parametrize("approvals", [1, 5])
def test_deciders_come_along(approvals, django_assert_num_queries):
    run = RunFactory()
    for _ in range(approvals):
        ApprovalFactory(run=run, status=Approval.Status.APPROVED, decided_by=UserFactory(first_name="Pat"))
    with django_assert_num_queries(5):
        found = run_get(project=run.project, environment="work", run=run.id)
        assert {approval.decider for approval in found.approvals.all()} == {"Pat"}


def test_the_detail_knows_the_usual_durations():
    earlier, now = RunFactory(), timezone.now()
    built = {"status": NodeExecution.Status.BUILT, "finished_at": now}
    NodeExecutionFactory(run=earlier, node="sum_up", started_at=now - timedelta(seconds=20), **built)
    run = RunFactory(project=earlier.project)
    NodeExecutionFactory(run=run, node="sum_up")
    NodeExecutionFactory(run=run, node="export")
    found = run_get_detail(project=run.project, environment="work", run=run.id, user=run.created_by)
    assert found.usual_durations == {"sum_up": 20.0}
