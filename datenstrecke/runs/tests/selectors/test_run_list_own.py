from datetime import timedelta

from django.utils import timezone

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.runs.models import Run
from datenstrecke.runs.selectors.runs import run_list_own
from datenstrecke.runs.tests.factories import RunFactory
from datenstrecke.users.tests.factories import UserFactory


def test_what_goes_on_comes_before_what_ended_last(owner):
    now = timezone.now()
    older, newer = (
        RunFactory(created_by=owner, status=Run.Status.FAILED, finished_at=now - timedelta(hours=hours))
        for hours in (3, 1)
    )
    running = RunFactory(created_by=owner, environment="prod", status=Run.Status.RUNNING)
    RunFactory(status=Run.Status.RUNNING)
    assert list(run_list_own(user=owner)) == [running, newer, older]
    assert list(run_list_own(user=owner, limit=2)) == [running, newer]


def test_own_runs_need_a_role_where_they_ran(roles):
    user, project = UserFactory(), ProjectFactory()
    dev, _ = (RunFactory(created_by=user, project=project, environment=name) for name in ("work", "prod"))
    assert list(run_list_own(user=user)) == []
    BindingFactory(user=user, project=project, environments="dev")
    assert list(run_list_own(user=user)) == [dev]
