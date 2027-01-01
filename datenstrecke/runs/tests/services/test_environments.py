from datetime import timedelta

import pytest
from django.utils import timezone
from pygit2 import GitError

from datenstrecke.integrations.environments import environment_name
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.services.environments import environments_collect


@pytest.fixture
def environment(settings, tmp_path):
    """Make the environment of a lockfile."""
    settings.ENVIRONMENTS_DIR = tmp_path / "environments"

    def make(lock):
        folder = settings.ENVIRONMENTS_DIR / environment_name(lock.encode())
        folder.mkdir(parents=True)
        (folder / ".ready").touch()
        return folder

    return make


def test_the_environment_of_every_branch_stays(shop, environment):
    texts = {"main": "version = 1", "work": "version = 2"}
    for branch, text in texts.items():
        repositories.commit_write(folder_of("shop"), branch, {"uv.lock": text}, "Lock", "Olga", "owner@example.com")
    kept, gone = [environment(text) for text in texts.values()], environment("version = 0")
    later = timezone.now() + timedelta(days=8)
    assert environments_collect() == []
    assert environments_collect(now=later) == [gone.name]
    assert all(folder.exists() for folder in kept)
    repositories.branch_delete(folder_of("shop"), "work")
    assert environments_collect(now=later) == [kept[1].name]


def test_nothing_is_deleted_while_a_project_cannot_be_read(shop, environment):
    folder = environment("version = 0")
    ProjectFactory(slug="lost")
    with pytest.raises(GitError):
        environments_collect(now=timezone.now() + timedelta(days=8))
    assert folder.exists()
