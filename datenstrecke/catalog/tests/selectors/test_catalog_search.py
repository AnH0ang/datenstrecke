import pytest

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.catalog.selectors.search import catalog_search
from datenstrecke.projects import repositories
from datenstrecke.projects.services.projects import project_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.tests.utils import build
from datenstrecke.users.tests.factories import UserFactory

LABELLED = """\
description: What customers have bought

datasets:
  orders:
    connection: files
    path: orders.parquet
    owner: Anna Berg
    tags: [money, daily]
    trust: certified
    columns: {amount: In euros}

  old_orders:
    description: The orders of the system before
    connection: files
    path: old.parquet
    trust: deprecated
    instead: orders
"""


@pytest.fixture
def two(shop, owner):
    """`shop`, and a second project with labels, whose name is not in `shop`."""
    project = project_create(slug="sales", actor=owner)
    repositories.commit_write(
        folder_of("sales"), "main", {"flows/sales.yaml": LABELLED}, "Add", "Olga", "owner@example.com"
    )
    return shop, project


def names(user, text, **options):
    entries = catalog_search(user=user, text=text, limit=options.pop("limit", 8), **options)
    return [(entry.kind, entry.project, entry.name) for entry in entries]


def test_it_finds_in_every_project_with_the_best_first(two, owner):
    assert names(owner, "orders") == [
        ("table", "sales", "orders"),
        ("table", "shop", "orders"),
        ("table", "sales", "old_orders"),
    ]
    assert names(owner, "orders", limit=1) == [("table", "sales", "orders")]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("bought", [("flow", "sales", "flows/sales.yaml")]),
        ("system before", [("table", "sales", "old_orders")]),
        ("berg", [("table", "sales", "orders")]),
        ("tag:money", [("table", "sales", "orders")]),
        ("tag:anna", []),
        ("owner:anna sales", [("table", "sales", "orders")]),
        ("trust:deprecated", [("table", "sales", "old_orders")]),
        ("euros", [("column", "sales", "amount")]),
        ("nothing like this", []),
        ("  ", []),
    ],
)
def test_it_finds_by_description_tag_owner_and_label(two, owner, text, expected):
    assert names(owner, text) == expected


def test_the_name_of_a_project_does_not_find_all_that_is_in_it(two, owner):
    assert names(owner, "shop") == []
    assert names(owner, "shop orders") == [("table", "shop", "orders")]


def test_columns_that_were_built_are_found(shop, owner, inline):
    assert names(owner, "kind") == []
    build(shop, owner, inline, environment="prod")
    assert names(owner, "kind") == [("column", "shop", "kind")] * 2


def test_nobody_sees_what_they_may_not_read(two, owner, inline):
    build(two[0], owner, inline, environment="prod")
    user = UserFactory()
    assert names(user, "orders") == []
    BindingFactory(user=user, role_name="viewer", project=two[0], environments="dev")
    # The flows have no environment, but what prod holds takes a role there.
    assert names(user, "orders") == [("table", "shop", "orders")]
    assert names(user, "kind") == []


def test_a_model_is_one(server, owner):
    project_create(slug="churn", actor=owner, template="churn")
    assert ("model", "churn", "churn_model") in names(owner, "churn_model")


def test_a_report_is_found_by_its_title_and_its_text(two, owner):
    reports = {
        "reports/week.yaml": "title: Sales of the week\ndescription: What the shops sold\nitems: []\n",
        "reports/broken.yaml": "titel: Sales\n",
    }
    repositories.commit_write(folder_of("sales"), "main", reports, "Add reports", "Olga", "owner@example.com")
    assert names(owner, "of the week") == [("report", "sales", "week")]
    assert names(owner, "shops sold") == [("report", "sales", "week")]
    assert names(owner, "broken") == [("report", "sales", "broken")]
    assert names(UserFactory(), "week") == []
