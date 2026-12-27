import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import PATH, save


def test_a_commit_can_be_reverted(shop, owner):
    commit = save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)")).commit
    repositories.commit_revert("shop", "work", commit, "Olga", "")
    assert "SUM(amount)" in repositories.file_read("shop", "work", PATH)[0]
    first = repositories.commit_list("shop", "work")[-1].id
    with pytest.raises(ApplicationError, match="first commit"):
        repositories.commit_revert("shop", "work", first, "Olga", "")


def test_a_checkout_never_changes(shop, owner):
    commit = repositories.commit_get("shop", "work").id
    folder = repositories.checkout("shop", commit)
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    assert repositories.checkout("shop", commit) == folder
    assert "SUM(amount)" in (folder / PATH).read_text()
