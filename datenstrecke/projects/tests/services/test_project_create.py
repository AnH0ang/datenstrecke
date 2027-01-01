import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.services.branches import branch_create
from datenstrecke.projects.services.projects import project_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.services.triggers import trigger_pause


@pytest.mark.parametrize("url", ["file:///etc", "/tmp/x", "http://host/x", "https://user:pw@host/x", "ssh://host/x"])
def test_only_https_remotes(server, owner, url):
    with pytest.raises(ApplicationError, match="https address"):
        project_create(slug="other", actor=owner, remote_url=url)


@pytest.mark.parametrize("template", ["churn", "bakery", "bikeshare"])
def test_an_example_is_ready_to_build(server, owner, inline, template):
    project = project_create(slug="mine", actor=owner, template=template)
    branch_create(project=project, name="work")
    for environment in ("prod", "work"):
        # A worker reads the schema of every source, so this goes through each connection and the uploads.
        found = task_run(project=project, environment=environment, task="inspect")
        assert found["diagnostics"] == []
        assert "build" in {step["action"] for step in found["steps"].values()}


def test_the_triggers_of_a_new_project_wait(server, owner, inline, monkeypatch):
    example = project_create(slug="mine", actor=owner, template="churn")
    monkeypatch.setattr(
        repositories, "repository_clone", lambda slug, url, token: repositories.repository_copy(folder_of("mine"), slug)
    )
    cloned = project_create(slug="cloned", actor=owner, remote_url="https://host/x.git")
    for project in (example, cloned):
        assert {view.name: view.paused for view in trigger_list(project=project)[0]} == {
            "weekly_scores": True, "monthly_retrain": True,
        }  # fmt: skip
    # Resuming one of them writes the schedules, and the other one goes on waiting.
    trigger_pause(project=example, name="weekly_scores", paused=False)
    assert {name: found["paused"] for name, found in inline.schedules.items()} == {
        "trigger:mine:weekly_scores": False, "trigger:mine:monthly_retrain": True,
    }  # fmt: skip
