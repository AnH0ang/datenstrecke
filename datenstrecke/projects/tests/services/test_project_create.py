import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services import task_run
from datenstrecke.projects.services.branches import branch_create
from datenstrecke.projects.services.projects import project_create


@pytest.mark.parametrize("url", ["file:///etc", "/tmp/x", "http://host/x", "https://user:pw@host/x", "ssh://host/x"])
def test_only_https_remotes(server, owner, url):
    with pytest.raises(ApplicationError, match="https address"):
        project_create(slug="other", actor=owner, remote_url=url)


@pytest.mark.parametrize("template", ["churn", "bikeshare"])
def test_an_example_is_ready_to_build(server, owner, inline, template):
    project = project_create(slug="mine", actor=owner, template=template)
    branch_create(project=project, name="work")
    for environment in ("prod", "work"):
        # A worker reads the schema of every source, so this goes through each connection and the uploads.
        found = task_run(project=project, environment=environment, task="inspect")
        assert found["diagnostics"] == []
        assert "build" in {step["action"] for step in found["steps"].values()}
