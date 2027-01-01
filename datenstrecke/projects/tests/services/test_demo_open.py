import pytest

from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.services import demos
from datenstrecke.projects.services.demos import demo_open
from datenstrecke.projects.services.projects import project_create, project_delete
from datenstrecke.runs.models import Run
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def newcomer(roles):
    return UserFactory()


def test_a_newcomer_gets_a_project_that_is_being_built(server, inline, newcomer):
    project = demo_open(actor=newcomer)
    assert (project.slug, project.demo, project.created_by) == ("demo", True, newcomer)
    assert "flow:write" in scopes_effective(user=newcomer, project="demo", environment="dev")
    run = Run.objects.get()
    assert (run.project, run.environment, run.targets, run.created_by) == (project, "prod", [], newcomer)
    assert inline(str(run.id)) == "succeeded"


def test_everybody_has_one_of_their_own(server, inline, newcomer):
    first = demo_open(actor=newcomer)
    assert demo_open(actor=newcomer) == first
    assert demo_open(actor=UserFactory()).slug == "demo-2"
    assert Run.objects.count() == 2
    project_delete(project=first)
    assert demo_open(actor=newcomer).slug == "demo"


def test_a_key_that_means_something_to_somebody_is_left_alone(server, owner, newcomer, inline, monkeypatch):
    project_create(slug="demo", actor=owner)
    # Another project already shares its data with whoever is called like this.
    monkeypatch.setattr(demos, "key_awaited", lambda name, **_: name == "demo-2")
    assert demo_open(actor=newcomer).slug == "demo-3"


def test_somebody_else_can_take_the_key_at_the_same_moment(server, newcomer, inline, monkeypatch):
    other = demo_open(actor=UserFactory())
    # The first look was a moment before the other project was saved, so only the database notices.
    keys = iter(["demo", "demo-2"])
    monkeypatch.setattr(demos, "demo_key", lambda **_: next(keys))
    monkeypatch.setattr(Project, "full_clean", lambda project: None)
    assert demo_open(actor=newcomer).slug == "demo-2"
    assert repositories.files_read(other.folder, "main")
