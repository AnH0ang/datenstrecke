import json

import polars as pl
import pytest
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.tests.client import got, posted, reason
from datenstrecke.server.tests.work import build

SHOP = "/projects/shop"


async def test_rows_are_filtered_sorted_and_paged(shop, owner, inline, client_of, db_session):
    await build(db_session, shop, owner, inline)
    client = await client_of(owner)
    body = {"filters": [{"column": "amount", "op": "gt", "value": "1"}], "sort": "amount", "descending": True}
    response = await client.post(f"{SHOP}/nodes/totals/rows?env=work", json=body)
    assert pl.read_ipc_stream(response.content).to_dicts() == [
        {"kind": "a", "amount": 4.0},
        {"kind": "b", "amount": 2.0},
    ]
    assert json.loads(response.headers["X-Preview"]) == {"offset": 0, "total": 2, "datasets": ["totals"]}
    # A file that is read in place has rows as well.
    response = await client.post(f"{SHOP}/nodes/orders/rows?env=work", json={"offset": 2, "rows": 5})
    assert pl.read_ipc_stream(response.content)["id"].to_list() == [3]
    wrong = {"filters": [{"column": "kind", "op": "is"}]}
    assert (await client.post(f"{SHOP}/nodes/totals/rows?env=work", json=wrong)).status_code == 400


async def test_a_query_runs_over_all_datasets_and_is_recorded(shop, owner, inline, client_of, db_session):
    await build(db_session, shop, owner, inline)
    client, address = await client_of(owner), f"{SHOP}/query?env=work"
    query = "SELECT o.id, t.amount FROM orders o JOIN totals t ON t.kind = o.kind ORDER BY o.id"
    response = await client.post(address, json={"query": query, "rows": 2})
    assert pl.read_ipc_stream(response.content).to_dicts() == [{"id": 1, "amount": 4.0}, {"id": 2, "amount": 2.0}]
    assert json.loads(response.headers["X-Preview"])["total"] == 3
    assert (await client.post(address, json={"query": "SELECT * FROM 'other.csv'"})).status_code == 400
    entries = await db_session.scalars(
        select(m.AuditEntry).where(m.AuditEntry.operation == "query_run").order_by(m.AuditEntry.id)
    )
    assert [(entry.target, entry.outcome) for entry in entries] == [("orders, totals", "allowed"), ("", "failed")]


async def test_a_chart_shows_a_dataset_or_a_query(shop, owner, inline, client_of):
    client, address = await client_of(owner), f"{SHOP}/charts?env=work"
    chart = {"kind": "bar", "x": "kind", "y": "amount", "measure": "sum"}
    for source in ({"node": "orders"}, {"query": "SELECT * FROM orders"}):
        found = await posted(client, address, **chart, **source)
        assert (found["places"], [point["y"] for point in found["points"]]) == (["a", "b"], [4.0, 2.0])
    for source in ({}, {"node": "orders", "query": "SELECT * FROM orders"}):
        assert reason(await client.post(address, json={**chart, **source})) == (400, "Give either node or query")


async def test_statistics_need_no_snapshot(shop, owner, inline, client_of):
    client = await client_of(owner)
    profile = await got(client, f"{SHOP}/nodes/orders/profile?env=work")
    amount = next(column for column in profile["columns"] if column["name"] == "amount")
    assert (profile["rows"], amount["median"], amount["q75"], amount["outliers"]) == (3, 2.0, 2.5, 0)
    relations = await got(client, f"{SHOP}/nodes/orders/relations?env=work&target=amount")
    assert [(item["b"], item["measure"], item["value"]) for item in relations["relations"]] == [
        ("id", "pearson", 1.0),
        ("kind", "correlation_ratio", 0.0),
    ]


@pytest.mark.parametrize("name", ["nodes/orders/rows", "query", "charts"])
async def test_a_viewer_sees_statistics_and_no_rows(shop, inline, client_of, make, name):
    client = await client_of(await make.member(shop, "viewer", "dev"))
    refused = await client.post(f"{SHOP}/{name}?env=work", json={})
    assert reason(refused) == (403, "Missing scope dataset:preview")
    assert (await client.get(f"{SHOP}/nodes/orders/profile?env=work")).status_code == 200
