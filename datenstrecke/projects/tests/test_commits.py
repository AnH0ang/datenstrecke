import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.selectors.changes import change_get
from datenstrecke.projects.services.branches import branch_create, branch_delete, branch_merge, branch_update
from datenstrecke.projects.services.commits import FileWrite, commit_create, file_merge
from datenstrecke.projects.services.projects import project_create
from datenstrecke.runs.tests.factories import BindingFactory, UserFactory

PATH = "flows/main.yaml"


def hash_of(branch="work", path=PATH):
    return next(file.hash for file in repositories.file_list("shop", branch) if file.path == path)


def save(project, actor, text, branch="work", path=PATH, base="now"):
    base = hash_of(branch, path) if base == "now" else base
    files = [FileWrite(path=path, content=text, base_hash=base)]
    return commit_create(project=project, branch=branch, message="Edit", files=files, actor=actor)


def test_a_save_is_formatted_and_committed(shop, owner):
    done = save(shop, owner, FLOW.replace("    type: query\n", "").replace(
        "    outputs: {data: totals}\n", "    outputs: {data: totals}   # sums\n    type: query\n"))  # fmt: skip
    assert done.changed
    text = done.files[0]["content"]
    assert text.index("type: query") < text.index("inputs: {data: orders}")
    assert "# sums" in text
    assert repositories.commit_list("shop", "work")[0].author == "Olga"


def test_the_same_text_makes_no_commit(shop, owner):
    assert not save(shop, owner, FLOW).changed


def test_main_is_protected(shop, owner):
    with pytest.raises(ApplicationError, match="through a publish"):
        save(shop, owner, FLOW, branch="main")


def test_a_stale_hash_is_refused_and_can_be_merged(shop, owner):
    base = hash_of()
    save(shop, owner, FLOW.replace("orders.parquet", "orders2.parquet"))
    mine = FLOW.replace("out/totals.parquet", "out/mine.parquet")
    with pytest.raises(ApplicationError) as caught:
        save(shop, owner, mine, base=base)
    assert caught.value.code == "stale_file"
    merged = file_merge(project=shop, branch="work", path=PATH, base_hash=base, content=mine)
    assert not merged["conflict"]
    assert "orders2.parquet" in merged["content"]
    assert "out/mine.parquet" in merged["content"]
    assert save(shop, owner, merged["content"], base=merged["base_hash"]).changed


def test_an_invalid_flow_is_refused_with_its_line(shop, owner):
    message = r"flows/main.yaml:17: sum_up: No dataset order. Did you mean orders\?"
    with pytest.raises(ApplicationError, match=message):
        save(shop, owner, FLOW.replace("inputs: {data: orders}", "inputs: {data: order}"))


@pytest.mark.parametrize("path", ["../x.yaml", "/etc/passwd", ".git/config", "a/../../b"])
def test_paths_stay_in_the_repository(shop, owner, path):
    with pytest.raises(ApplicationError, match="not a valid path"):
        save(shop, owner, "x", path=path, base=None)


@pytest.mark.parametrize("name", ["prod", "a..b", "-x", "a//b", "x.lock", "a b", "refs/@{1}"])
def test_branch_names(shop, name):
    with pytest.raises(ApplicationError):
        branch_create(project=shop, name=name)


@pytest.mark.parametrize("url", ["file:///etc", "/tmp/x", "http://host/x", "https://user:pw@host/x", "ssh://host/x"])
def test_only_https_remotes(server, owner, url):
    with pytest.raises(ApplicationError, match="https address"):
        project_create(slug="other", actor=owner, remote_url=url)


def test_code_needs_its_own_scope(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="analyst", project=shop, environments="dev")
    body = {"branch": "work", "files": [{"path": "steps/a.py", "content": "x = 1\n"}]}
    response = client_of(user).post("/api/v1/projects/shop/commits", body, format="json")
    assert response.json()["errors"][0]["detail"] == "Missing scope code:write"
    body["files"] = [{"path": "flows/new.yaml", "content": "transforms: {}\n"}]
    assert client_of(user).post("/api/v1/projects/shop/commits", body, format="json").status_code == 200


def test_the_change_lists_nodes_and_files(shop, owner):
    extra = "  copy:\n    type: sync\n    inputs: {data: totals}\n    outputs: {data: extra}\n\n  export:"
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)").replace("  export:", extra))
    change = change_get(project=shop, branch="work")
    assert (change.ahead, change.behind) == (1, 0)
    assert [(node.node, node.role, node.type, node.status) for node in change.nodes] == [
        ("copy", "transform", "sync", "added"),
        ("extra", "dataset", "table", "added"),
        ("sum_up", "transform", "query", "changed"),
    ]
    assert [file.path for file in change.files] == [PATH]


def test_conflicts_are_shown_and_resolved(shop, owner):
    branch_create(project=shop, name="other")
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    save(shop, owner, FLOW.replace("SUM(amount)", "MIN(amount)"), branch="other")
    branch_merge(project=shop, branch="other", actor=owner)
    change = change_get(project=shop, branch="work")
    assert "<<<<<<<" in change.conflicts[PATH]
    with pytest.raises(ApplicationError, match="Both sides"):
        branch_update(project=shop, branch="work", resolutions={}, actor=owner)
    with pytest.raises(ApplicationError, match="markers"):
        branch_update(project=shop, branch="work", resolutions=change.conflicts, actor=owner)
    fixed = FLOW.replace("SUM(amount)", "AVG(amount)")
    branch_update(project=shop, branch="work", resolutions={PATH: fixed}, actor=owner)
    assert change_get(project=shop, branch="work").conflicts == {}
    branch_merge(project=shop, branch="work", actor=owner)
    assert "AVG(amount)" in repositories.file_read("shop", "main", PATH)[0]


def test_a_commit_can_be_reverted(shop, owner):
    commit = save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)")).commit
    repositories.commit_revert("shop", "work", commit, "Olga", "")
    assert "SUM(amount)" in repositories.file_read("shop", "work", PATH)[0]
    first = repositories.commit_list("shop", "work")[-1].id
    with pytest.raises(ApplicationError, match="first commit"):
        repositories.commit_revert("shop", "work", first, "Olga", "")


def test_deleting_a_branch_keeps_main(shop):
    branch_delete(project=shop, name="work")
    assert [branch.name for branch in repositories.branch_list("shop")] == ["main"]
    with pytest.raises(ApplicationError, match="cannot be deleted"):
        branch_delete(project=shop, name="main")


def test_a_checkout_never_changes(shop, owner):
    commit = repositories.commit_get("shop", "work").id
    folder = repositories.checkout("shop", commit)
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    assert repositories.checkout("shop", commit) == folder
    assert "SUM(amount)" in (folder / PATH).read_text()
