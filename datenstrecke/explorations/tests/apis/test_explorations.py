import json

import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.runs.tests.utils import build
from datenstrecke.users.tests.factories import UserFactory


def address(name, *args):
    return reverse(f"api:explorations:{name}", args=["shop", *args], query={"env": "work"})


def test_rows_are_filtered_sorted_and_paged(shop, owner, inline, client_of):
    build(shop, owner, inline)
    client = client_of(owner)
    body = {"filters": [{"column": "amount", "op": "gt", "value": "1"}], "sort": "amount", "descending": True}
    response = client.post(address("row-list", "totals"), body, format="json")
    assert pl.read_ipc_stream(response.content).to_dicts() == [
        {"kind": "a", "amount": 4.0},
        {"kind": "b", "amount": 2.0},
    ]
    assert json.loads(response["X-Preview"]) == {"offset": 0, "total": 2, "datasets": ["totals"]}
    # A file that is read in place has rows as well.
    response = client.post(address("row-list", "orders"), {"offset": 2, "rows": 5}, format="json")
    assert pl.read_ipc_stream(response.content)["id"].to_list() == [3]
    wrong = client.post(address("row-list", "totals"), {"filters": [{"column": "kind", "op": "is"}]}, format="json")
    assert wrong.status_code == 400


def test_a_query_runs_over_all_datasets_and_is_recorded(shop, owner, inline, client_of):
    build(shop, owner, inline)
    client = client_of(owner)
    query = "SELECT o.id, t.amount FROM orders o JOIN totals t ON t.kind = o.kind ORDER BY o.id"
    response = client.post(address("query-run"), {"query": query, "rows": 2}, format="json")
    assert pl.read_ipc_stream(response.content).to_dicts() == [{"id": 1, "amount": 4.0}, {"id": 2, "amount": 2.0}]
    assert json.loads(response["X-Preview"])["total"] == 3
    refused = client.post(address("query-run"), {"query": "SELECT * FROM 'other.csv'"}, format="json")
    assert refused.status_code == 400
    entries = AuditEntry.objects.filter(operation="query_run").order_by("created_at")
    assert [(entry.target, entry.outcome) for entry in entries] == [("orders, totals", "allowed"), ("", "failed")]


def test_a_chart_shows_a_dataset_or_a_query(shop, owner, inline, client_of):
    client = client_of(owner)
    chart = {"kind": "bar", "x": "kind", "y": "amount", "measure": "sum"}
    for source in ({"node": "orders"}, {"query": "SELECT * FROM orders"}):
        found = client.post(address("chart-create"), {**chart, **source}, format="json").json()
        assert (found["places"], [point["y"] for point in found["points"]]) == (["a", "b"], [4.0, 2.0])
    for source in ({}, {"node": "orders", "query": "SELECT * FROM orders"}):
        wrong = client.post(address("chart-create"), {**chart, **source}, format="json")
        assert wrong.json()["errors"][0]["detail"] == "Give either node or query"


def test_statistics_need_no_snapshot(shop, owner, inline, client_of):
    client = client_of(owner)
    profile = client.get(address("profile-get", "orders")).json()
    amount = next(column for column in profile["columns"] if column["name"] == "amount")
    assert (profile["rows"], amount["median"], amount["q75"], amount["outliers"]) == (3, 2.0, 2.5, 0)
    relations = client.get(address("relation-list", "orders"), {"env": "work", "target": "amount"}).json()
    assert [(item["b"], item["measure"], item["value"]) for item in relations["relations"]] == [
        ("id", "pearson", 1.0),
        ("kind", "correlation_ratio", 0.0),
    ]


@pytest.mark.parametrize("name", ["row-list", "query-run", "chart-create"])
def test_a_viewer_sees_statistics_and_no_rows(shop, inline, client_of, name):
    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop, environments="dev")
    client = client_of(viewer)
    args = ["orders"] if name == "row-list" else []
    refused = client.post(address(name, *args), {}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope dataset:preview")
    assert client.get(address("profile-get", "orders")).status_code == 200
