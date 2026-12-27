import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.services.projects import project_create


@pytest.mark.parametrize("url", ["file:///etc", "/tmp/x", "http://host/x", "https://user:pw@host/x", "ssh://host/x"])
def test_only_https_remotes(server, owner, url):
    with pytest.raises(ApplicationError, match="https address"):
        project_create(slug="other", actor=owner, remote_url=url)
