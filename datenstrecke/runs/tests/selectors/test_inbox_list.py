from datetime import timedelta

from django.utils import timezone

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.inbox import inbox_list
from datenstrecke.runs.services.alerts import failure_open
from datenstrecke.runs.tests.factories import ApprovalFactory, NodeExecutionFactory, RunFactory
from datenstrecke.users.tests.factories import UserFactory


def test_who_may_not_approve_sees_that_it_waits(roles):
    approval = ApprovalFactory(node="totals")
    viewer, operator = UserFactory(), UserFactory()
    BindingFactory(user=viewer, project=approval.run.project, role_name="viewer")
    BindingFactory(user=operator, project=approval.run.project, role_name="operator")
    assert [(item.kind, item.node, item.can_decide) for item in inbox_list(user=viewer)] == [
        ("approval", "totals", False)
    ]
    assert inbox_list(user=operator)[0].can_decide
    assert inbox_list(user=UserFactory()) == []


def test_a_failure_in_prod_stays_until_a_run_succeeds(owner):
    project, now = ProjectFactory(), timezone.now()
    values = {"project": project, "environment": "prod"}
    failed = RunFactory(**values, status=Run.Status.FAILED, finished_at=now - timedelta(hours=2))
    error = "checks failed: unique: kind; pointer not moved"
    NodeExecutionFactory(run=failed, node="sum_up", status=NodeExecution.Status.FAILED, error=error)
    failure_open(run=failed, event="check_failed")
    RunFactory(**values, status=Run.Status.CANCELLED, finished_at=now - timedelta(hours=1))
    assert [(item.kind, item.run, item.node) for item in inbox_list(user=owner)] == [("check", failed, "sum_up")]
    RunFactory(**values, status=Run.Status.SUCCEEDED, finished_at=now)
    assert inbox_list(user=owner) == []


def test_failures_in_prod_need_a_role_in_prod(roles):
    failed = RunFactory(environment="prod", status=Run.Status.FAILED, finished_at=timezone.now())
    failure_open(run=failed, event="run_failed")
    dev, prod = UserFactory(), UserFactory()
    BindingFactory(user=dev, project=failed.project, environments="dev")
    BindingFactory(user=prod, project=failed.project, environments="prod")
    assert inbox_list(user=dev) == []
    assert [item.run for item in inbox_list(user=prod)] == [failed]
