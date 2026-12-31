"""The git host through the API: connecting it, comparing, and taking its commits into a branch."""

import pygit2
import pytest
from django.urls import reverse

from datenstrecke.projects.models import MAIN
from datenstrecke.projects.services import projects
from datenstrecke.runs.tests.services.test_remote_sync import FLOW, Host, flow
from datenstrecke.runs.tests.utils import edit


@pytest.fixture
def host(tmp_path, monkeypatch):
    # The rule is tested where it is. Here the host is a folder.
    monkeypatch.setattr(projects, "remote_check", lambda url: None)
    return Host(tmp_path / "host.git")


def test_a_host_is_connected_compared_and_merged(shop, owner, inline, client_of, host):
    client = client_of(owner)

    def post(name, body=None):
        answer = client.post(reverse(f"api:projects:{name}", args=["shop"]), body or {}, format="json")
        assert answer.status_code == 200, answer.json()
        return answer.json()

    def get(name, **query):
        return client.get(reverse(f"api:projects:{name}", args=["shop"], query=query)).json()

    assert get("change-get", branch="work")["remote"] is None
    connected = post("project-update", {"remote_url": host.path, "remote_pull": True, "remote_kind": "github"})
    assert (connected["remote_pull"], connected["remote_kind"], connected["remote_synced_at"]) == (True, "github", None)
    assert post("project-sync")["remote_synced_at"]
    assert host.heads().keys() == {MAIN, "work"}
    assert get("remote-get") == {"checks": True, "problems": []}

    text = flow(shop)
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    host.commit("work", {FLOW: text.replace("SUM(amount)", "MIN(amount)")})
    post("project-sync")
    [problem] = get("remote-get")["problems"]
    assert problem["branch"] == "work"
    remote = get("change-get", branch="work")["remote"]
    assert remote["pull_request_url"].endswith("/compare/main...work?expand=1")
    assert [item["source"] for item in remote["held"]] == ["remote"]
    resolved = {FLOW: text.replace("SUM(amount)", "MIN(amount)")}
    post("branch-update", {"branch": "work", "source": "remote", "resolutions": resolved})
    post("project-sync")
    assert get("remote-get")["problems"] == []
    assert host.repo.branches.local["work"].peel(pygit2.Commit).tree[FLOW].data.decode() == flow(shop)
