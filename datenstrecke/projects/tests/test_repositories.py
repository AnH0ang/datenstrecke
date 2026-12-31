import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import PATH, folder_of, save


def test_a_commit_can_be_reverted(shop, owner):
    commit = save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)")).commit
    repositories.commit_revert(folder_of("shop"), "work", commit, "Olga", "")
    assert "SUM(amount)" in repositories.file_read(folder_of("shop"), "work", PATH)[0]
    first = repositories.commit_list(folder_of("shop"), "work")[-1].id
    with pytest.raises(ApplicationError, match="first commit"):
        repositories.commit_revert(folder_of("shop"), "work", first, "Olga", "")


def test_a_checkout_never_changes(shop, owner):
    commit = repositories.commit_get(folder_of("shop"), "work").id
    folder = repositories.checkout(folder_of("shop"), commit)
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    assert repositories.checkout(folder_of("shop"), commit) == folder
    assert "SUM(amount)" in (folder / PATH).read_text()


def test_a_checkout_of_a_branch_is_the_one_of_its_newest_commit(shop, owner):
    before = repositories.checkout(folder_of("shop"), "work")
    commit = save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)")).commit
    assert (
        repositories.checkout(folder_of("shop"), "work") == repositories.checkout(folder_of("shop"), commit) != before
    )


def test_a_checkout_stays_inside_of_its_project(shop):
    repositories.repository_create("other")
    commit = repositories.commit_write("other", "main", {PATH: FLOW}, "Add a flow", "Olga", "owner@example.com")
    repositories.checkout("other", commit)
    with pytest.raises(ApplicationError) as error:
        repositories.checkout(folder_of("shop"), f"../other/{commit}")
    assert error.value.code == "unknown_ref"
