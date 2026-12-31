"""What each git host is told about the check of a commit, and where."""

import json

import httpx
import pytest

from datenstrecke.projects.hosts import Verdict, base, host_of
from datenstrecke.projects.models import Project

PASSED = Verdict("success", "The check for prod passed", "https://studio.test/projects/shop/changes?env=work")


@pytest.fixture
def sent(monkeypatch):
    """The requests, which all get the same answer."""
    answer = {"status": 201}
    found = [answer]

    def post(url, *, json, headers, **_):
        found.append((url, json, headers))
        return httpx.Response(answer["status"], request=httpx.Request("POST", url), text="who are you")

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(base, "address_check", lambda url: None)
    return found


def host(url, kind=""):
    return host_of(Project(slug="shop", remote_url=url, remote_token="hush", remote_kind=kind))


@pytest.mark.parametrize(
    ("url", "kind", "address"),
    [
        ("https://github.com/acme/shop.git", "", "https://api.github.com/repos/acme/shop"),
        ("https://git.acme.com/data/shop", "github", "https://git.acme.com/api/v3/repos/data/shop"),
        ("https://gitlab.com/acme/data/shop.git", "", "https://gitlab.com/api/v4/projects/acme%2Fdata%2Fshop"),
        ("https://codeberg.org/acme/shop.git", "", "https://codeberg.org/api/v1/repos/acme/shop"),
        ("https://acme.com/git/data/shop.git", "gitea", "https://acme.com/git/api/v1/repos/data/shop"),
    ],
)
def test_each_host_has_its_own_address(sent, url, kind, address):
    host(url, kind).verdict_send("abc", PASSED)
    _, (where, body, headers) = sent
    assert (where, body["state"], body["target_url"]) == (f"{address}/statuses/abc", "success", PASSED.link)
    assert "datenstrecke" in (body.get("context"), body.get("name"))
    assert "hush" in json.dumps(headers)
    assert "hush" not in json.dumps(body)


def test_gitlab_has_other_words(sent):
    found = host("https://gitlab.com/acme/shop")
    for state in ("pending", "failure"):
        found.verdict_send("abc", Verdict(state, "x" * 400))
    assert [body["state"] for _, body, _ in sent[1:]] == ["running", "failed"]
    assert len(sent[1][1]["description"]) == 255


def test_a_refusal_does_not_repeat_what_the_host_says(sent):
    sent[0]["status"] = 403
    with pytest.raises(OSError, match=r"^api.github.com answered 403 Forbidden$"):
        host("https://github.com/acme/shop.git").verdict_send("abc", PASSED)


@pytest.mark.parametrize(
    ("url", "kind"),
    [("https://git.acme.com/shop.git", ""), ("https://github.com/acme/shop.git", "none"), ("", "github")],
)
def test_a_host_that_nobody_knows_hears_nothing(url, kind):
    assert host(url, kind) is None


def test_the_page_for_a_new_pull_request():
    branch = "feature/größe"
    pages = [host(url).pull_request_url(branch) for url in ("https://github.com/a/b.git", "https://codeberg.org/a/b")]
    assert pages == [
        "https://github.com/a/b/compare/main...feature/gr%C3%B6%C3%9Fe?expand=1",
        "https://codeberg.org/a/b/compare/main...feature/gr%C3%B6%C3%9Fe",
    ]
    assert "source_branch%5D=feature%2Fgr" in host("https://gitlab.com/a/b").pull_request_url(branch)
