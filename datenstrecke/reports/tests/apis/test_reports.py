import pytest
from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.projects import repositories
from datenstrecke.runs.tests.utils import build
from datenstrecke.users.tests.factories import UserFactory

REPORT = """\
title: Sales
description: What we sell
items:
  - type: text
    text: "## All kinds"

  - type: chart
    dataset: totals
    kind: bar
    x: kind
    y: amount
    measure: sum

  - type: table
    query: SELECT id FROM orders ORDER BY id DESC
    rows: 2
    shares: [id]
    totals: [{column: id}]
    subtotals: id

  - type: chart
    dataset: orders
    kind: bar
    x: gone
"""


def write(branch, text, file="reports/sales.yaml"):
    repositories.commit_write("shop", branch, {file: text}, "Write a report", "Olga", "owner@example.com")


@pytest.fixture
def viewer(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop, environments="all")
    return user


def test_the_reports_of_a_branch_are_listed(shop, viewer, client_of):
    write("work", REPORT)
    write("work", "title: 5\n", "reports/broken.yaml")
    address = reverse("api:reports:report-list", args=["shop"])
    client = client_of(viewer)
    assert client.get(address).json() == {"reports": []}
    broken, sales = client.get(address, {"ref": "work"}).json()["reports"]
    assert (broken["title"], broken["problem"]) == ("broken", "Input should be a valid string")
    assert sales == {
        "name": "sales",
        "file": "reports/sales.yaml",
        "title": "Sales",
        "description": "What we sell",
        "viewers": False,
        "send_to": [],
        "items": 4,
        "problem": "",
    }


def test_a_report_answers_item_by_item(shop, owner, inline, client_of):
    write("work", REPORT)
    run = build(shop, owner, inline)
    address = reverse("api:reports:report-get", args=["shop", "sales"], query={"env": "work"})
    text, chart, table, wrong = client_of(owner).get(address).json()["items"]
    assert (text["chart"], text["table"], text["error"]) == (None, None, "")
    assert (chart["chart"]["places"], [point["y"] for point in chart["chart"]["points"]]) == (["a", "b"], [4.0, 2.0])
    # It is as old as the snapshot that it reads, and a file that is read in place has no age.
    assert chart["built_at"][:16] <= run.finished_at.isoformat()[:16]
    assert table["built_at"] is None
    assert table["table"] == {
        "columns": [{"name": "id", "type": "Int64", "whole": 6}],
        "rows": [[3], [2]],
        "total": 3,
        "totals": [{"column": "id", "measure": "sum", "value": 6}],
        "subtotals": [
            {"after": 1, "column": "id", "totals": [{"column": "id", "measure": "sum", "value": 3}]},
            {"after": 2, "column": "id", "totals": [{"column": "id", "measure": "sum", "value": 2}]},
        ],
    }
    assert (wrong["chart"], wrong["error"]) == (None, "Column gone not found. Valid columns: id, kind, amount")
    entry = AuditEntry.objects.get(operation="report_get")
    assert entry.target == "sales/totals, orders"


def test_viewers_see_the_numbers_of_a_report_that_was_published_for_them(shop, viewer, inline, client_of):
    client = client_of(viewer)

    def status(name, env):
        return client.get(reverse("api:reports:report-get", args=["shop", name], query={"env": env})).status_code

    opened = REPORT.replace("title: Sales\n", "title: Sales\nviewers: true\n")
    write("main", REPORT)
    write("main", opened, "reports/open.yaml")
    write("work", opened, "reports/open.yaml")
    assert status("sales", "prod") == 403
    assert status("open", "prod") == 200
    # On a branch, whoever may write flows could otherwise read rows through a report.
    assert status("open", "work") == 403
    assert status("gone", "prod") == 404


def test_a_report_is_saved_without_the_right_to_write_code(shop, client_of):
    analyst = UserFactory()
    BindingFactory(user=analyst, role_name="analyst", project=shop, environments="all")
    body = {"branch": "work", "message": "Add a report", "files": [{"path": "reports/sales.yaml", "content": REPORT}]}
    address = reverse("api:projects:commit-create", args=["shop"])
    assert client_of(analyst).post(address, body, format="json").status_code == 200
    body["files"][0] = {"path": "reports/wrong.yaml", "content": "title: x\nitems: [{type: chart, dataset: ordrs}]\n"}
    refused = client_of(analyst).post(address, body, format="json").json()["errors"][0]
    assert refused["detail"] == "reports/wrong.yaml:3: Missing field kind"


def test_a_broken_report_stops_no_build(shop, owner, inline):
    write("work", "title: x\nitems: [{type: table, dataset: gone}]\n")
    assert build(shop, owner, inline).status == "succeeded"
