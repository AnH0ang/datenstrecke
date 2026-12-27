import pytest

from datenstrecke.access.selectors import audit_list
from datenstrecke.access.services import audit_record


@pytest.fixture
def entries(owner):
    audit_record(actor=owner, operation="run_create", project="shop", target="abc")
    audit_record(actor=owner, operation="role_create")


def operations(**values):
    return {entry.operation for entry in audit_list(**values)}


def test_a_project_sees_only_its_own_entries(entries):
    assert operations(project="shop") == {"run_create"}
    assert operations() == {"run_create", "role_create"}


@pytest.mark.parametrize(
    ("search", "expected"),
    [("RUN_", {"run_create"}), ("abc", {"run_create"}), ("owner@", {"run_create", "role_create"}), ("nothing", set())],
)
def test_the_search_looks_at_who_did_what_to_what(entries, search, expected):
    assert operations(filters={"search": search}) == expected


def test_an_empty_search_filters_nothing(entries):
    assert len(operations(filters={"search": ""})) == 2
