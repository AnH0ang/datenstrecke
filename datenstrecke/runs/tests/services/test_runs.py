import pytest
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.runs.models import Approval, NodeExecution, Run
from datenstrecke.runs.services.nodes import node_fail
from datenstrecke.runs.services.runs import run_cancel, run_create, run_fail, run_finish
from datenstrecke.runs.tests.factories import ApprovalFactory, NodeExecutionFactory, RunFactory

STATUS = NodeExecution.Status


def test_a_run_that_cannot_start_has_failed(shop, owner, monkeypatch, django_capture_on_commit_callbacks):
    def offline(*args, **options):
        raise ApplicationError("The workflow service cannot be reached", code="temporal_offline")

    monkeypatch.setattr(temporal, "workflow_start", offline)
    with pytest.raises(ApplicationError), django_capture_on_commit_callbacks(execute=True):
        run_create(project=shop, environment="work", actor=owner)
    run = Run.objects.get()
    assert (run.status, run.error) == ("failed", "The workflow service cannot be reached")


def test_only_an_active_run_can_be_cancelled(db, monkeypatch):
    cancelled = []
    monkeypatch.setattr(temporal, "workflow_cancel", cancelled.append)
    run = RunFactory(status=Run.Status.RUNNING)
    run_cancel(run=run)
    assert cancelled == [str(run.id)]
    with pytest.raises(ApplicationError, match="already ended"):
        run_cancel(run=RunFactory(status=Run.Status.SUCCEEDED))


def test_a_cancelled_run_leaves_nothing_open(db):
    run = RunFactory(status=Run.Status.RUNNING)
    done = NodeExecutionFactory(run=run, status=STATUS.BUILT)
    left = NodeExecutionFactory(run=run, status=STATUS.WAITING)
    approval = ApprovalFactory(run=run)
    assert run_finish(run_id=str(run.id), cancelled=True) == "cancelled"
    for item in (run, done, left, approval):
        item.refresh_from_db()
    assert (done.status, left.status, left.error) == ("built", "skipped", "the run was cancelled")
    assert (approval.status, run.finished_at is not None) == (Approval.Status.EXPIRED, True)


def test_a_run_that_cannot_be_planned_ends_with_the_reason(db):
    run = RunFactory(status=Run.Status.RUNNING)
    run_fail(run_id=str(run.id), error="out of memory" + "." * 1000)
    assert run_finish(run_id=str(run.id), cancelled=False) == "failed"
    run.refresh_from_db()
    assert (run.status, run.error[:14], len(run.error)) == ("failed", "out of memory.", 1000)
    assert run.finished_at is not None


def test_what_reads_a_failed_step_is_skipped(db):
    run = RunFactory(status=Run.Status.RUNNING)
    failed = NodeExecutionFactory(run=run, status=STATUS.RUNNING)
    current = NodeExecutionFactory(run=run, status=STATUS.REUSED, needs=[failed.node])
    after = NodeExecutionFactory(run=run, status=STATUS.REUSED, needs=[current.node])
    other = NodeExecutionFactory(run=run, status=STATUS.REUSED)
    node_fail(run_id=str(run.id), node=failed.node, error="out of memory")
    assert run_finish(run_id=str(run.id), cancelled=False) == "failed"
    assert dict(run.nodes.values_list("node", "status")) == {
        failed.node: "failed",
        current.node: "skipped",
        after.node: "skipped",
        other.node: "reused",
    }


def test_a_run_finishes_once(db):
    run = RunFactory(status=Run.Status.SUCCEEDED, finished_at=timezone.now())
    assert run_finish(run_id=str(run.id), cancelled=True) == "succeeded"
    run.delete()
    assert run_finish(run_id="01900000-0000-7000-8000-000000000000", cancelled=False) == "nothing"
