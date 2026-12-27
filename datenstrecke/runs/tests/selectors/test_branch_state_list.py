from datetime import timedelta

from django.utils import timezone

from datenstrecke.projects.services.branches import branch_create
from datenstrecke.runs.models import NodeExecution
from datenstrecke.runs.selectors.branches import branch_state_list
from datenstrecke.runs.tests.factories import NodeExecutionFactory, SnapshotFactory


def test_branches_know_what_their_environment_holds(shop):
    now, status = timezone.now(), NodeExecution.Status
    SnapshotFactory(project=shop, environment="work", size=10)
    SnapshotFactory(project=shop, environment="work", size=5)
    SnapshotFactory(environment="work", size=100)
    for state, ago in ((status.BUILT, 2), (status.FAILED, 1), (status.REUSED, 0)):
        finished = now - timedelta(hours=ago)
        NodeExecutionFactory(run__project=shop, run__environment="work", status=state, finished_at=finished)
    main, work = branch_state_list(project=shop)
    assert (main.name, main.environment, main.protected) == ("main", "prod", True)
    assert (main.storage, main.last_built_at) == (0, None)
    assert (work.name, work.environment, work.protected) == ("work", "work", False)
    assert (work.storage, work.last_built_at) == (15, now - timedelta(hours=1))


def test_more_branches_need_no_more_queries(shop, django_assert_num_queries):
    for name in ("one", "two", "three"):
        branch_create(project=shop, name=name)
    with django_assert_num_queries(2):
        assert len(branch_state_list(project=shop)) == 5
