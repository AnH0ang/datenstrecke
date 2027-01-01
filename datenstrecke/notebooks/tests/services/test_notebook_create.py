import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.notebooks.selectors import notebook_list
from datenstrecke.notebooks.services.notebooks import notebook_create
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of


def test_a_notebook_is_a_file_of_the_branch(shop, owner):
    path = notebook_create(project=shop, branch="work", name="explore", dataset="totals", actor=owner)
    assert path == "notebooks/explore.py"
    text, _ = repositories.file_read(folder_of("shop"), "work", path)
    assert 'ds.dataset("totals").collect()' in text
    compile(text, path, "exec")
    assert [file.path for file in notebook_list(project=shop, ref="work")] == [path]
    assert notebook_list(project=shop, ref="main") == []


def test_a_notebook_is_not_replaced(shop, owner):
    values = {"project": shop, "branch": "work", "name": "explore", "actor": owner}
    notebook_create(**values, dataset="")
    with pytest.raises(ApplicationError, match="newer version"):
        notebook_create(**values, dataset="totals")
