"""Which run brought the data that an environment has now."""

import pytest
from django.utils import timezone

from datenstrecke.runs.selectors.snapshots import datasets_renewed
from datenstrecke.runs.tests.factories import NodeExecutionFactory, PointerFactory, RunFactory, SnapshotFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def run():
    """A run in `prod` with a step that did something and one that had nothing to do."""

    def start(project=None):
        values = {"project": project} if project else {}
        run = RunFactory(environment="prod", started_at=timezone.now(), **values)
        NodeExecutionFactory(run=run, node="sum_up", outputs=["totals"], attempts=1)
        NodeExecutionFactory(run=run, node="count", outputs=["counts"], attempts=0)
        return run

    return start


def point(run, node, built_in="prod", by=None):
    snapshot = SnapshotFactory(project=run.project, node=node, environment=built_in, run=by)
    PointerFactory(snapshot=snapshot, environment="prod")


def test_a_run_renews_what_it_built(run):
    mine = run()
    point(mine, "totals", by=mine)
    point(mine, "counts", by=mine)
    assert datasets_renewed(run=mine) == {"totals"}


def test_what_a_branch_has_built_is_new_in_prod(run):
    mine = run()
    point(mine, "totals", built_in="work")
    assert datasets_renewed(run=mine) == {"totals"}


def test_of_two_runs_at_once_only_the_one_that_built_it_counts(run):
    first = run()
    second = run(first.project)
    point(first, "totals", by=first)
    assert [datasets_renewed(run=item) for item in (first, second)] == [{"totals"}, set()]


def test_what_was_there_before_the_run_is_not_new(run):
    point(before := run(), "totals", built_in="work")
    assert datasets_renewed(run=run(before.project)) == set()
