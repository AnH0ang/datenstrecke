import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.packages.requirements import (
    Requirement,
    requirement_build,
    requirement_parse,
    requirement_replace,
    requirements_read,
)


@pytest.mark.parametrize(
    ("text", "name", "extras", "version", "rest"),
    [
        ("humanize", "humanize", [], "", ""),
        ("polars[database, iceberg] >=2.2,<3", "polars", ["database", "iceberg"], ">=2.2,<3", ""),
        ("scikit_learn==1.10 ; sys_platform == 'linux'", "scikit_learn", [], "==1.10", " ; sys_platform == 'linux'"),
        ("mine @ git+https://git.test/mine", "mine", [], "", " @ git+https://git.test/mine"),
    ],
)
def test_a_dependency_is_taken_apart(text, name, extras, version, rest):
    found = requirement_parse(text)
    assert (found.name, found.extras, found.version, found.rest) == (name, extras, version, rest)


@pytest.mark.parametrize(
    ("version", "written"),
    [("", "tiny"), ("2.1", "tiny==2.1"), (">= 2, < 3", "tiny>=2,<3"), ("~=1.4", "tiny~=1.4"), ("2.*", "tiny==2.*")],
)
def test_a_bare_version_means_exactly_that_one(version, written):
    assert requirement_build(name="tiny", extras=[], version=version).written() == written


@pytest.mark.parametrize(
    "values",
    [
        {"name": "--index-url=https://index.test"},
        {"name": "tiny @ file:///etc"},
        {"name": "../tiny"},
        {"version": "newest"},
        {"version": "1; import os"},
        {"extras": ["a]"]},
    ],
)
def test_nothing_but_a_name_and_a_version_reaches_uv(values):
    with pytest.raises(ApplicationError, match="is not"):
        requirement_build(**{"name": "tiny", "extras": [], "version": "", **values})


def test_a_replaced_entry_leaves_the_rest_of_the_file_alone():
    text = "[project]\ndependencies = [\n  'tiny>=1',  # pinned by hand\n  \"base\",\n]\n"
    entry = requirements_read(text)[0]
    after = requirement_replace(text, entry, Requirement("tiny", ["fast"], "==2"))
    assert after == text.replace("'tiny>=1'", '"tiny[fast]==2"')


def test_an_entry_that_is_there_twice_is_left_to_a_person():
    text = "[project]\ndependencies = ['tiny']\n[dependency-groups]\ndev = ['tiny']\n"
    with pytest.raises(ApplicationError, match="only a person can change"):
        requirement_replace(text, requirements_read(text)[0], Requirement("tiny", version="==2"))
