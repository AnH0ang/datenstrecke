import pytest

from datenstrecke.access.selectors.audit import audit_list
from datenstrecke.access.services.audit import audit_record
from datenstrecke.projects.models import Project
from datenstrecke.projects.tests.factories import ProjectFactory


@pytest.fixture
def entries(shop, owner):
    audit_record(actor=owner, operation="run_create", project="shop", target="abc")
    audit_record(actor=owner, operation="role_create")


def operations(**values):
    return {entry.operation for entry in audit_list(**values)}


def test_a_project_sees_only_its_own_entries(entries):
    assert operations(project="shop") == {"run_create"}
    assert operations() == {"run_create", "role_create"}


def test_whoever_gets_a_name_later_does_not_see_the_log_from_before(entries, shop, owner):
    Project.objects.filter(id=shop.id).delete()
    again = ProjectFactory(slug="shop")
    audit_record(actor=owner, operation="commit_create", project="shop")
    assert operations(project=again.slug) == {"commit_create"}
    assert "run_create" in operations()


@pytest.mark.parametrize(
    ("search", "expected"),
    [("RUN_", {"run_create"}), ("abc", {"run_create"}), ("owner@", {"run_create", "role_create"}), ("nothing", set())],
)
def test_the_search_looks_at_who_did_what_to_what(entries, search, expected):
    assert operations(filters={"search": search}) == expected


def test_an_empty_search_filters_nothing(entries):
    assert len(operations(filters={"search": ""})) == 2
