import pytest

from datenstrecke.runs.models import Approval, Pointer, Snapshot
from datenstrecke.runs.services.approvals import approval_apply, approval_decide
from datenstrecke.runs.services.nodes import node_execute
from datenstrecke.runs.services.runs import run_create
from datenstrecke.runs.tests.utils import build, edit, statuses

pytestmark = pytest.mark.django_db


def pointer(environment):
    return Pointer.objects.get(node="totals", environment=environment).fingerprint


def test_a_forced_build_leaves_the_rows_of_other_environments(shop, owner, inline):
    build(shop, owner, inline)
    build(shop, owner, inline, environment="prod")
    first = pointer("prod")
    run = build(shop, owner, inline, targets=["totals"], force=True)
    assert statuses(run)["sum_up"] == "built"
    assert pointer("prod") == first != pointer("work")
    assert Snapshot.objects.get(node="totals", run=run).fingerprint == pointer("work")
    # What reads the new rows is built from them, and nothing is left to do afterwards.
    assert statuses(build(shop, owner, inline)) == {"orders": "inlined", "sum_up": "reused", "export": "built"}
    assert set(statuses(build(shop, owner, inline)).values()) == {"inlined", "reused"}


def test_an_approval_does_not_count_for_the_rows_of_a_forced_build(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- approval: work")

    def decided(**options):
        run = run_create(project=shop, environment="work", actor=owner, **options)
        assert inline(str(run.id)) == "waiting"
        approval_decide(run=run, node="totals", approve=True, comment="", actor=owner)
        assert approval_apply(run_id=str(run.id), node="sum_up") == "approved"
        assert node_execute(run_id=str(run.id), node="sum_up", beat=lambda: None) == "good"
        return pointer("work")

    assert decided() != decided(targets=["totals"], force=True)
    assert Approval.objects.count() == 2
    # The step ran once for each build: what a person approved is what became current.
    assert Snapshot.objects.filter(node="totals").count() == 2
