import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.runs.models import Approval, Pointer
from datenstrecke.runs.selectors.inbox import inbox_list
from datenstrecke.runs.services.approvals import approval_apply, approval_decide
from datenstrecke.runs.services.nodes import node_execute
from datenstrecke.runs.services.runs import run_create, run_finish
from datenstrecke.runs.tests.utils import build, edit

pytestmark = pytest.mark.django_db


def test_an_approval_holds_the_pointer(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- unique: [kind]\n      - approval: work")
    run = run_create(project=shop, environment="work", actor=owner)
    assert inline(str(run.id)) == "waiting"
    assert run.nodes.get(node="sum_up").status == "waiting"
    assert not Pointer.objects.filter(node="totals").exists()
    assert (inbox_list(user=owner)[0].kind, inbox_list(user=owner)[0].node) == ("approval", "totals")
    approval_decide(run=run, node="totals", approve=True, comment="fine", actor=owner)
    # The workflow takes the decision and runs the step once more, which publishes the snapshot it finds.
    assert approval_apply(run_id=str(run.id), node="sum_up") == "approved"
    assert node_execute(run_id=str(run.id), node="sum_up", beat=lambda: None) == "good"
    assert run.nodes.get(node="sum_up").status == "built"
    assert Pointer.objects.get(node="totals").moved_by == owner
    assert node_execute(run_id=str(run.id), node="export", beat=lambda: None) == "good"
    assert run_finish(run_id=str(run.id), cancelled=False) == "succeeded"
    # The decision stays with the snapshot, so nobody is asked twice.
    again = build(shop, owner, inline)
    assert again.status == "succeeded"
    assert Approval.objects.count() == 1


def test_a_rejection_fails_the_step(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- approval: work")
    run = run_create(project=shop, environment="work", actor=owner)
    inline(str(run.id))
    approval_decide(run=run, node="totals", approve=False, comment="too few rows", actor=owner)
    assert approval_apply(run_id=str(run.id), node="sum_up") == "failed"
    assert run.nodes.get(node="sum_up").error == "totals rejected by Olga: too few rows"
    assert not Pointer.objects.filter(node="totals").exists()
    with pytest.raises(ApplicationError, match="does not wait"):
        approval_decide(run=run, node="totals", approve=True, comment="", actor=owner)
