import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.selectors.files import (
    AGENTS,
    LONGEST,
    agents_file_get,
    code_is_new,
    file_get,
    file_list,
    flow_file_list,
    path_is_code,
)
from datenstrecke.projects.tests.utils import CODE, PATH, folder_of, save


def test_files_are_listed_at_one_commit(shop):
    listing = file_list(project=shop, ref="work")
    assert listing.commit == repositories.commit_get(folder_of("shop"), "work").id
    assert {"datenstrecke.yaml", "flows/main.yaml", "uv.lock"} <= {file.path for file in listing.files}


def test_the_editor_gets_the_manifest_and_the_flows(shop):
    listing = flow_file_list(project=shop, ref="work")
    assert [file.path for file in listing.files] == ["datenstrecke.yaml", "flows/main.yaml"]
    assert listing.files[1] == file_get(project=shop, ref="work", path="flows/main.yaml")
    assert listing.files[1].content == FLOW


def test_unknown_files_and_branches(shop):
    with pytest.raises(ApplicationError, match="No file nope"):
        file_get(project=shop, ref="work", path="nope")
    with pytest.raises(ApplicationError, match="No branch or commit nope"):
        file_list(project=shop, ref="nope")


def test_the_rules_for_language_models_are_one_file_of_the_branch(shop, owner):
    assert agents_file_get(project=shop, ref="work").text == ""
    save(shop, owner, "Amounts are in euros\n", path=AGENTS, base=None)
    for path in (f"steps/{AGENTS}", "agents.md", "CLAUDE.md"):
        save(shop, owner, "Read me instead\n", path=path, base=None)
    found = agents_file_get(project=shop, ref="work")
    assert (found.text, found.cut) == ("Amounts are in euros", False)
    assert agents_file_get(project=shop, ref="main").text == ""
    with pytest.raises(ApplicationError, match="No branch or commit nope"):
        agents_file_get(project=shop, ref="nope")


def test_long_rules_end_with_a_whole_line(shop, owner):
    save(shop, owner, "Amounts are in euros\n" * 1000, path=AGENTS, base=None)
    found = agents_file_get(project=shop, ref="work")
    assert (found.cut, found.size) == (True, 1000 * 21 - 1)
    assert LONGEST - 21 < len(found.text) <= LONGEST
    assert set(found.text.split("\n")) == {"Amounts are in euros"}


@pytest.mark.parametrize("path", ["steps/a.py", "AGENTS.md", "uv.lock", "pyproject.toml", "notebooks/a.py"])
def test_what_runs_is_code(path):
    assert path_is_code(path)


@pytest.mark.parametrize("path", ["datenstrecke.yaml", "flows/a.yaml", "tests/a.csv"])
def test_what_is_only_read_is_no_code(path):
    assert not path_is_code(path)


def test_code_is_new_when_no_version_has_it(shop, owner):
    save(shop, owner, FLOW + CODE)
    other = {PATH: FLOW + CODE.replace("* 2", "* 3")}
    assert not code_is_new(project=shop, refs=["work"], files={})
    assert not code_is_new(project=shop, refs=["work"], files={PATH: FLOW.replace("SUM", "MAX") + CODE})
    assert not code_is_new(project=shop, refs=["work"], files={PATH: None})
    assert code_is_new(project=shop, refs=["work"], files=other)
    assert code_is_new(project=shop, refs=["main"], files={PATH: FLOW + CODE})
    assert not code_is_new(project=shop, refs=["main", "work"], files={PATH: FLOW + CODE})
