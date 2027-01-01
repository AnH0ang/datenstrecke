"""Two sides of a repository. The git host is a bare repository on the disk, and a colleague works in a clone of it."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pygit2
import pytest
from pygit2.enums import FileMode

from datenstrecke.access.models import AuditEntry
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.hosts import Verdict, github
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.projects import changes_link
from datenstrecke.projects.selectors.remotes import remote_get, remote_side_get
from datenstrecke.projects.services.branches import branch_create, branch_delete, branch_update
from datenstrecke.projects.services.projects import project_update
from datenstrecke.projects.services.remotes import remote_forget
from datenstrecke.runs.models import Pointer
from datenstrecke.runs.services import remote_checks, remote_sync
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.tests.utils import build, edit

pytestmark = pytest.mark.django_db
FLOW = "flows/main.yaml"


class Host:
    """The other side, with short names for what a colleague does there."""

    def __init__(self, path: Path) -> None:
        self.path = str(path)
        self.repo = pygit2.init_repository(self.path, bare=True, initial_head=MAIN)

    def heads(self) -> dict[str, str]:
        return {name: str(self.repo.branches.local[name].target) for name in self.repo.branches.local}

    def commit(
        self, branch: str, files: dict[str, str], start: str = MAIN, *, age: int = 0, parents: list[str] | None = None
    ) -> str:
        """A commit that somebody pushes. `parents` rewrites the branch."""
        origin = self.repo.branches.local.get(branch) or self.repo.branches.local.get(start)
        index = pygit2.Index()
        if origin:
            index.read_tree(origin.peel(pygit2.Commit).tree)
        for path, text in files.items():
            index.add(pygit2.IndexEntry(path, self.repo.create_blob(text.encode()), FileMode.BLOB))
        moment = int((datetime.now(UTC) - timedelta(days=age)).timestamp())
        who = pygit2.Signature("Cleo", "cleo@example.com", moment)
        before = [pygit2.Oid(hex=one) for one in parents] if parents is not None else [origin.target] if origin else []
        commit = self.repo.create_commit(None, who, who, "Work there", index.write_tree(self.repo), before)
        self.repo.references.create(f"refs/heads/{branch}", commit, force=True)
        return str(commit)

    def text(self, branch: str, path: str) -> str:
        return self.repo.branches.local[branch].peel(pygit2.Commit).tree[path].data.decode()

    def merge(self, branch: str) -> str:
        """As the button of a pull request does it."""
        main, other = self.repo.branches.local[MAIN].target, self.repo.branches.local[branch].target
        tree = self.repo.merge_commits(main, other).write_tree(self.repo)
        who = pygit2.Signature("Cleo", "cleo@example.com")
        commit = self.repo.create_commit(f"refs/heads/{MAIN}", who, who, "Merge it", tree, [main, other])
        return str(commit)

    def delete(self, branch: str) -> None:
        self.repo.branches.local.delete(branch)


@pytest.fixture
def host(tmp_path, shop, inline):
    """Connected, and both sides are the same."""
    found = Host(tmp_path / "host.git")
    # The service would refuse a path, which is what keeps people out of the disk of the server.
    shop.remote_url, shop.remote_pull = found.path, True
    shop.save()
    sync(shop)
    assert found.heads() == here(shop)
    return found


def sync(project, *, again: bool = False) -> None:
    remote_sync.remote_sync(project_id=str(project.id), again=again)
    project.refresh_from_db()


def here(project) -> dict[str, str]:
    return repositories.heads_under(project.folder, "refs/heads/")


def problems(project) -> dict[str, str]:
    return {branch.name: branch.problem for branch in remote_get(project=project).problems}


def flow(project, branch: str = "work") -> str:
    return repositories.file_read(project.folder, branch, FLOW)[0]


def test_commits_go_in_both_directions(shop, owner, host):
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    sync(shop)
    assert "MAX(amount)" in host.text("work", FLOW)
    commit = host.commit("work", {"README.md": "Written there\n"})
    sync(shop)
    assert here(shop)["work"] == commit
    assert not shop.remote_error
    assert not problems(shop)


def test_a_branch_from_there_gets_an_environment(shop, owner, host, inline):
    build(shop, owner, inline, environment="prod")
    commit = host.commit("idea", {"README.md": "An idea\n"})
    host.commit("ancient", {"README.md": "Forgotten\n"}, age=60)
    host.commit("pages", {"index.html": "<p>"}, parents=[])
    sync(shop)
    assert here(shop)["idea"] == commit
    # Neither what nobody has touched for months, nor what has nothing to do with the project.
    assert {"ancient", "pages"}.isdisjoint(here(shop))
    assert Pointer.objects.filter(environment="idea", node="totals").exists()


def test_a_deleted_branch_goes_away_on_the_other_side(shop, owner, host):
    branch_create(project=shop, name="mine")
    host.commit("theirs", {"README.md": "x\n"})
    sync(shop)
    assert host.heads() == here(shop)
    assert {"mine", "theirs"} <= here(shop).keys()
    branch_delete(project=shop, name="mine")
    host.delete("theirs")
    sync(shop)
    assert host.heads().keys() == here(shop).keys() == {MAIN, "work"}


def test_work_that_only_one_side_has_outlives_a_deletion(shop, owner, host):
    host.delete("work")
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    sync(shop)
    assert "MAX(amount)" in host.text("work", FLOW)
    branch_delete(project=shop, name="work")
    commit = host.commit("work", {"README.md": "Still at it\n"})
    sync(shop)
    assert here(shop)["work"] == commit


def test_new_commits_on_both_sides_are_merged(shop, owner, host):
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    host.commit("work", {"README.md": "Written there\n"})
    sync(shop)
    assert host.heads() == here(shop)
    assert "MAX(amount)" in host.text("work", FLOW)
    assert host.text("work", "README.md") == "Written there\n"


def test_a_conflict_waits_for_a_person_and_overwrites_nothing(shop, owner, host):
    text = flow(shop)
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    mine, theirs = here(shop)["work"], host.commit("work", {FLOW: text.replace("SUM(amount)", "MIN(amount)")})
    sync(shop)
    assert (here(shop)["work"], host.heads()["work"]) == (mine, theirs)
    assert problems(shop)["work"].startswith("work was changed here and on the git host, in the same lines of flows/")
    [held] = remote_side_get(project=shop, branch="work").held
    assert (held.source, held.mergeable) == ("remote", True)
    assert "<<<<<<<" in held.conflicts[FLOW]
    solved = {FLOW: text.replace("SUM(amount)", "MIN(amount) + 0")}
    with pytest.raises(ApplicationError, match="Both sides changed the same lines"):
        branch_update(project=shop, branch="work", resolutions={}, actor=owner, source="remote")
    branch_update(project=shop, branch="work", resolutions=solved, actor=owner, source="remote")
    sync(shop)
    assert host.heads() == here(shop)
    assert not problems(shop)


def test_a_branch_that_was_rewritten_there_is_taken_as_it_is(shop, owner, host):
    first = host.commit("idea", {"README.md": "One\n"})
    sync(shop)
    rewritten = host.commit("idea", {"README.md": "Two\n"}, parents=[host.heads()[MAIN]])
    assert first != rewritten
    sync(shop)
    assert here(shop)["idea"] == rewritten


def test_a_pull_request_that_is_merged_there_is_published_here(shop, owner, host, inline):
    trigger = '\ntriggers:\n  nightly:\n    cron: "0 5 * * *"\n    build: [out]\n'
    manifest = repositories.file_read(shop.folder, "work", "datenstrecke.yaml")[0]
    host.commit("work", {"datenstrecke.yaml": manifest + trigger})
    merged = host.merge("work")
    host.delete("work")
    sync(shop)
    assert here(shop) == {MAIN: merged}
    assert "trigger:shop:nightly" in inline.schedules
    assert AuditEntry.objects.get(operation="remote_take").target == f"main at {merged[:7]}"


def test_main_from_there_has_to_pass_what_a_publish_has_to(shop, owner, host, monkeypatch):
    before = here(shop)[MAIN]
    broken = host.commit(MAIN, {FLOW: flow(shop, MAIN).replace("SUM(amount)", "SUM(nope)")})
    sync(shop)
    assert (here(shop)[MAIN], host.heads()[MAIN]) == (before, broken)
    assert "The check in prod failed" in problems(shop)[MAIN]
    # It is not checked again and again, but when a person asks for it.
    asked = []
    monkeypatch.setattr(remote_checks, "gate_check", lambda **values: asked.append(values["commit"]) or 0)
    sync(shop)
    assert not asked
    sync(shop, again=True)
    assert asked == [broken]
    assert here(shop)[MAIN] == broken


def test_what_says_nothing_about_the_commit_is_tried_again(shop, host, monkeypatch):
    commit = host.commit(MAIN, {"README.md": "New\n"})

    def offline(**_):
        raise ApplicationError("The interactive pool is offline", code="pool_offline")

    with monkeypatch.context() as patch:
        patch.setattr(remote_checks, "gate_check", offline)
        sync(shop)
    assert "offline" in problems(shop)[MAIN]
    sync(shop)
    assert here(shop)[MAIN] == commit
    assert not problems(shop)


def test_a_rule_about_a_second_person_holds_for_the_git_host_too(shop, owner, host):
    manifest = repositories.file_read(shop.folder, MAIN, "datenstrecke.yaml")[0]
    host.commit(MAIN, {"datenstrecke.yaml": f"{manifest}\nreview: {{publish: true}}\n"})
    sync(shop)
    sneaked = host.commit(MAIN, {"README.md": "Nobody has seen it\n"})
    sync(shop)
    assert here(shop)[MAIN] != sneaked
    assert "asks for a second person" in problems(shop)[MAIN]
    # The way out: merge it into a branch here, and publish that.
    [held] = remote_side_get(project=shop, branch="work").held
    assert (held.source, held.mergeable, held.conflicts) == ("remote-main", True, {})
    branch_update(project=shop, branch="work", resolutions={}, actor=owner, source="remote-main")
    assert remote_side_get(project=shop, branch="work").held == []
    branch_publish(project=shop, branch="work", build=False, actor=owner, unreviewed=True)
    sync(shop)
    assert host.heads()[MAIN] == here(shop)[MAIN]
    assert not problems(shop)


def test_both_sides_publish_at_the_same_time(shop, owner, host):
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    branch_publish(project=shop, branch="work", build=False, actor=owner)
    host.commit(MAIN, {"README.md": "Merged there meanwhile\n"})
    sync(shop)
    assert host.heads()[MAIN] == here(shop)[MAIN]
    assert "MAX(amount)" in host.text(MAIN, FLOW)
    assert host.text(MAIN, "README.md") == "Merged there meanwhile\n"


def test_a_repository_with_another_history_is_left_alone(shop, tmp_path, inline):
    other = Host(tmp_path / "other.git")
    commit = other.commit(MAIN, {"README.md": "Something else\n"})
    shop.remote_url, shop.remote_pull = other.path, True
    shop.save()
    before = here(shop)
    sync(shop)
    assert here(shop) == before
    assert other.heads()[MAIN] == commit
    assert "another history" in problems(shop)[MAIN]


@pytest.mark.parametrize("empty", [True, False])
def test_a_host_that_starts_anew_deletes_nothing_here(shop, host, tmp_path, empty):
    before, fresh = here(shop), Host(tmp_path / "fresh.git")
    shop.remote_url = fresh.path
    shop.save()
    if not empty:
        # A new address forgets what was the same with the old one.
        remote_forget(project=shop)
    sync(shop)
    assert here(shop) == fresh.heads() == before


def test_sending_only_never_overwrites(shop, owner, host):
    shop.remote_pull = False
    shop.save()
    theirs = host.commit("work", {"README.md": "Written there\n"})
    host.commit("idea", {"README.md": "x\n"})
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    branch_create(project=shop, name="mine")
    sync(shop)
    assert host.heads()["work"] == theirs
    assert "has commits on the git host that are not here" in problems(shop)["work"]
    assert "mine" in host.heads()
    assert "idea" not in here(shop)


def test_a_host_that_refuses_a_branch_is_not_asked_again(shop, owner, host, monkeypatch):
    asked = []

    def push(folder, url, token, *, names, gone):
        asked.extend(names)
        return dict.fromkeys(names, "protected branch hook declined")

    monkeypatch.setattr(repositories, "remote_push", push)
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    sync(shop)
    sync(shop)
    assert asked == ["work"]
    assert problems(shop)["work"] == "The git host refused it: protected branch hook declined"
    sync(shop, again=True)
    assert asked == ["work", "work"]


def test_a_host_that_cannot_be_reached_says_so(shop, host):
    shop.remote_url = f"{host.path}/nowhere"
    shop.save()
    synced = shop.remote_synced_at
    sync(shop)
    assert shop.remote_error
    assert shop.remote_synced_at == synced


def test_other_settings_of_the_host_start_anew(shop, host):
    def agreed():
        return repositories.heads_under(shop.folder, repositories.AGREED)

    assert agreed()
    project_update(project=shop, data={"keep_days": 3})
    assert agreed()
    project_update(project=shop, data={"remote_pull": False})
    assert not agreed()


@pytest.fixture
def told(shop, monkeypatch):
    """What GitHub hears about commits."""
    found = []
    monkeypatch.setattr(
        remote_checks, "host_of", lambda project: github.GitHub("https://github.com/acme/shop.git", "t")
    )
    monkeypatch.setattr(
        github.GitHub, "verdict_send", lambda self, commit, verdict: found.append((commit, verdict.state, verdict.text))
    )
    return found


def test_each_new_commit_of_a_branch_is_checked_once(shop, owner, host, told, monkeypatch):
    started = []
    monkeypatch.setattr(temporal, "workflow_start", lambda name, *args, **_: started.append((name, *args[1:])))
    sync(shop)
    # `work` has nothing that `main` has not, so there is nothing to merge.
    assert not started
    commit = host.commit("work", {"README.md": "Look\n"})
    sync(shop)
    assert started == [("remote_check", "work", commit)]
    remote_checks.remote_check(project_id=str(shop.id), branch="work", commit=commit)
    assert told == [(commit, "pending", "The check is running"), (commit, "success", "The check for prod passed")]
    sync(shop)
    assert len(started) == 1


def test_the_check_of_a_pull_request_says_what_is_wrong(shop, owner, host, told):
    def verdict(commit):
        sync(shop)
        remote_checks.remote_check(project_id=str(shop.id), branch="work", commit=commit)
        return told[-1][1:]

    text = flow(shop)
    state, said = verdict(host.commit("work", {FLOW: text.replace("SUM(amount)", "SUM(nope)")}))
    assert (state, "The check in prod failed" in said) == ("failure", True)
    host.commit(MAIN, {FLOW: text.replace("SUM(amount)", "MIN(amount)")})
    assert verdict(host.commit("work", {FLOW: text.replace("SUM(amount)", "MAX(amount)")})) == (
        "failure",
        f"It conflicts with main in {FLOW}",
    )


def test_a_token_that_may_not_say_it_is_a_problem_of_the_branch(shop, host, monkeypatch, told):
    def refuse(self, commit, verdict):
        raise OSError("api.github.com answered 403 Forbidden")

    monkeypatch.setattr(github.GitHub, "verdict_send", refuse)
    checked = []
    monkeypatch.setattr(remote_checks, "gate_check", lambda **values: checked.append(1) or 0)
    commit = host.commit("work", {"README.md": "Look\n"})
    sync(shop)
    remote_checks.remote_check(project_id=str(shop.id), branch="work", commit=commit)
    assert (
        "answered 403 Forbidden. Its token has to be allowed"
        in remote_side_get(project=shop, branch="work").check_error
    )
    # Nobody computes what nobody will hear.
    assert not checked


def test_a_path_out_of_a_checkout_is_refused(shop, host):
    blob = host.repo.create_blob(b"x")
    outside = host.repo.odb.write(pygit2.enums.ObjectType.TREE, b"100644 evil.txt\x00" + blob.raw)
    tree = host.repo.odb.write(pygit2.enums.ObjectType.TREE, b"40000 ..\x00" + outside.raw)
    who = pygit2.Signature("Mallory", "mallory@example.com")
    commit = host.repo.create_commit("refs/heads/evil", who, who, "x", tree, [host.repo.branches.local[MAIN].target])
    sync(shop)
    with pytest.raises(ApplicationError, match="is not a valid path"):
        repositories.checkout(shop.folder, str(commit))


def test_a_verdict_has_a_link(shop, host):
    link = changes_link(project=shop, branch="work")
    assert Verdict("success", "", link).link == "https://studio.test/projects/shop/changes?env=work"
