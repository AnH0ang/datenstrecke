import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.selectors.changes import change_get
from datenstrecke.projects.services.branches import branch_create, branch_delete, branch_merge, branch_update
from datenstrecke.projects.tests.utils import PATH, folder_of, save


@pytest.mark.parametrize("name", ["prod", "a..b", "-x", "a//b", "x.lock", "a b", "refs/@{1}"])
def test_branch_names(shop, name):
    with pytest.raises(ApplicationError):
        branch_create(project=shop, name=name)


def test_conflicts_are_shown_and_resolved(shop, owner):
    branch_create(project=shop, name="other")
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    save(shop, owner, FLOW.replace("SUM(amount)", "MIN(amount)"), branch="other")
    branch_merge(project=shop, branch="other", commit="other", actor=owner)
    change = change_get(project=shop, branch="work")
    assert "<<<<<<<" in change.conflicts[PATH]
    with pytest.raises(ApplicationError, match="Both sides"):
        branch_update(project=shop, branch="work", resolutions={}, actor=owner)
    with pytest.raises(ApplicationError, match="markers"):
        branch_update(project=shop, branch="work", resolutions=change.conflicts, actor=owner)
    fixed = FLOW.replace("SUM(amount)", "AVG(amount)")
    branch_update(project=shop, branch="work", resolutions={PATH: fixed}, actor=owner)
    assert change_get(project=shop, branch="work").conflicts == {}
    branch_merge(project=shop, branch="work", commit="work", actor=owner)
    assert "AVG(amount)" in repositories.file_read(folder_of("shop"), "main", PATH)[0]


def test_deleting_a_branch_keeps_main(shop):
    branch_delete(project=shop, name="work")
    assert [branch.name for branch in repositories.branch_list(folder_of("shop"))] == ["main"]
    with pytest.raises(ApplicationError, match="cannot be deleted"):
        branch_delete(project=shop, name="main")


def test_deleting_a_branch_forgets_what_was_usual_on_it(shop, django_capture_on_commit_callbacks):
    store = store_open(folder_of("shop"))
    for branch in ("work", "prod"):
        store.write(f"{store.history_folder(branch)}/totals/1.json", b"{}")
    with django_capture_on_commit_callbacks(execute=True):
        branch_delete(project=shop, name="work")
    assert not store.files.exists(store.history_folder("work"))
    assert store.files.exists(store.history_folder("prod"))
