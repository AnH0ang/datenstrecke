import pytest

from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.projects import project_delete
from datenstrecke.runs.models import Pointer, Run, Snapshot
from datenstrecke.runs.tests.utils import build

pytestmark = pytest.mark.django_db


def test_a_project_takes_its_runs_and_snapshots_along(shop, owner, inline, django_capture_on_commit_callbacks):
    build(shop, owner, inline)
    assert Pointer.objects.exists()
    with django_capture_on_commit_callbacks(execute=True):
        project_delete(project=shop)
    assert not any(model.objects.exists() for model in (Project, Snapshot, Pointer, Run))
    assert not repositories.repository_path("shop").exists()
