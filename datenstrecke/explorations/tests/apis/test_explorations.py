import json

import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.connections.tests.types.web_service import serving
from datenstrecke.integrations.store import store_open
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


def test_the_whole_result_of_a_query_is_a_file(shop, owner, inline, client_of):
    client = client_of(owner)
    query = "SELECT kind, id FROM orders ORDER BY id DESC"
    csv = client.post(address("query-export"), {"query": query, "file": "csv"}, format="json")
    assert b"".join(csv.streaming_content) == b"kind,id\na,3\nb,2\na,1\n"
    assert csv["Content-Disposition"] == 'attachment; filename="result.csv"'
    parquet = client.post(address("query-export"), {"query": query}, format="json")
    assert pl.read_parquet(b"".join(parquet.streaming_content))["id"].to_list() == [3, 2, 1]
    refused = client.post(address("query-export"), {"query": "SELECT nothing FROM orders"}, format="json")
    assert refused.json()["errors"][0]["detail"].startswith("Column nothing not found")
    # Nothing stays in the store.
    assert not list(server_previews(shop))
    entries = AuditEntry.objects.filter(operation="query_export", outcome="allowed")
    assert [entry.target for entry in entries] == ["orders", "orders"]


def server_previews(shop):
    store = store_open(shop.folder)
    return store.files.glob(f"{store.root}/.server/previews/*")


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


def test_a_heat_map_and_a_key_figure_have_axes_of_their_own(shop, owner, inline, client_of):
    client = client_of(owner)
    cells = {"node": "orders", "kind": "heatmap", "x": "kind", "row": "id", "y": "amount", "measure": "sum"}
    found = client.post(address("chart-create"), cells, format="json").json()
    assert (found["row_axis"]["places"], found["points"][0]["row"] in (1.0, 2.0, 3.0)) == ([1.0, 2.0, 3.0], True)
    figure = {"node": "orders", "kind": "figure", "y": "amount", "measure": "max"}
    found = client.post(address("chart-create"), figure, format="json").json()
    assert ([point["y"] for point in found["points"]], found["rows"]) == ([3.0], 3)


def test_a_request_is_tried_without_its_secret(shop, owner, inline, client_of):
    client = client_of(owner)
    with serving() as service:
        service.answer = lambda path, params, headers: {"items": [{"id": 1}], "you": headers["authorization"]}
        binding = {"type": "rest", "url": service.url, "sign_in": "bearer", "token": "hush"}
        connection_set(project=shop, name="api", description="", bindings={"dev": binding})
        asked = {"request": {"path": "orders", "rows": "items"}}
        found = client.post(address("request-try", "api"), asked, format="json")
        assert found.json()["lists"] == [{"path": "items", "rows": 1}]
        assert (found.json()["status"], found.json()["rows"]) == (200, 1)
        assert "Bearer •••" in found.json()["text"]
        assert "hush" not in found.content.decode()
        assert service.asked[0][3]["authorization"] == "Bearer hush"
        wrong = client.post(address("request-try", "api"), {"request": {"pages": {"type": "x"}}}, format="json")
        assert (wrong.status_code, len(service.asked)) == (400, 1)
        assert "request.pages" in wrong.json()["errors"][0]["detail"]
        assert client.post(address("request-try", "other"), asked, format="json").status_code == 400


def test_a_post_is_tried_by_who_may_build_and_where_the_connection_allows_it(shop, inline, client_of):
    """It can change something in the service, so seeing rows is not enough, whatever the request says."""
    asked = {"request": {"method": "POST", "path": "orders?key=1", "read_only": True}}
    looker, builder, elsewhere = UserFactory(), UserFactory(), UserFactory()
    for user, role in (
        (looker, RoleFactory(scopes=["dataset:preview"])),
        (elsewhere, RoleFactory(scopes=["dataset:*"])),
    ):
        BindingFactory(user=user, role=role, project=shop)
    BindingFactory(user=elsewhere, role_name="analyst", project=shop, environments="prod")
    BindingFactory(user=builder, role_name="analyst", project=shop, environments="dev")
    with serving() as service:
        service.answer = lambda path, params, headers: [{"id": 1}]
        binding = {"type": "rest", "url": service.url, "allow_post": True}
        connection_set(project=shop, name="api", description="", bindings={"dev": binding})
        for user in (looker, elsewhere):
            refused = client_of(user).post(address("request-try", "api"), asked, format="json")
            assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope flow:run")
        assert client_of(looker).post(address("request-try", "api"), {"request": {}}, format="json").status_code == 200
        assert [method for method, *_ in service.asked] == ["GET"]
        found = client_of(builder).post(address("request-try", "api"), asked, format="json").json()
        assert (found["rows"], [method for method, *_ in service.asked]) == (1, ["GET", "POST"])
        entries = AuditEntry.objects.filter(operation="request_try").order_by("created_at")
        assert [*entries.values_list("target", "outcome")] == [
            ("api: POST orders", "denied"),
            ("api: POST orders", "denied"),
            ("api", "allowed"),
            ("api: POST orders", "allowed"),
        ]
        connection_set(project=shop, name="api", description="", bindings={"dev": {**binding, "allow_post": False}})
        refused = client_of(builder).post(address("request-try", "api"), asked, format="json")
        assert (refused.status_code, len(service.asked)) == (400, 2)
        assert "This connection sends no POST" in refused.json()["errors"][0]["detail"]


@pytest.mark.parametrize("name", ["row-list", "query-run", "chart-create", "request-try"])
def test_a_viewer_sees_statistics_and_no_rows(shop, inline, client_of, name):
    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop, environments="dev")
    client = client_of(viewer)
    args = ["orders"] if name in ("row-list", "request-try") else []
    refused = client.post(address(name, *args), {}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope dataset:preview")
    assert client.get(address("profile-get", "orders")).status_code == 200
    refused = client.post(address("query-export"), {"query": "SELECT 1"}, format="json")
    assert refused.json()["errors"][0]["detail"] == "Missing scope dataset:export"
