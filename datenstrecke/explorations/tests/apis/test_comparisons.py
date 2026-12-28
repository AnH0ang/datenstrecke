import json

import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.runs.models import Pointer
from datenstrecke.runs.selectors.snapshots import pointers_get
from datenstrecke.runs.tests.utils import build, edit
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def changed(shop, owner, inline):
    """The branch counts the orders as well, and adds something to every sum of `a`. Body of a comparison with prod."""
    build(shop, owner, inline, environment="prod")
    edit(shop, owner, "agg: {amount: SUM(amount)}", "agg: {amount: \"SUM(amount) + SUM(kind = 'a')\", n: COUNT(*)}")
    build(shop, owner, inline)
    before, after = (pointers_get(project=shop, environment=name)["totals"] for name in ("prod", "work"))
    return {"before": before, "after": after, "against": "prod"}


def address(name, *args, env="work", app="explorations"):
    return reverse(f"api:{app}:{name}", args=["shop", *args], query={"env": env})


def test_a_branch_names_the_tables_that_are_not_as_in_prod(changed, owner, client_of):
    client = client_of(owner)
    found = client.get(address("data-change-list")).json()["changes"]
    # What is read in place has no snapshot. Both others were built from the new sums.
    assert [item["node"] for item in found] == ["totals", "out"]
    assert (found[0]["before"]["fingerprint"], found[0]["after"]["fingerprint"]) == (
        changed["before"],
        changed["after"],
    )
    assert found[0]["columns"] == [{"name": "n", "before": "", "after": "Int64"}]
    assert client.get(address("data-change-list", env="prod")).json() == {"changes": []}
    Pointer.objects.filter(environment="prod", node="totals").delete()
    found = client.get(address("data-change-list")).json()["changes"]
    assert (found[0]["node"], found[0]["before"], found[0]["columns"]) == ("totals", None, [])


def test_two_snapshots_are_compared_across_environments(changed, owner, client_of):
    client = client_of(owner)
    found = client.post(address("comparison-create", "totals"), changed, format="json").json()
    # The check of the dataset says that its kind names a row.
    assert found["rows"] == {"keys": ["kind"], "both": 2, "added": 0, "removed": 0, "changed": 1}
    amount = next(column for column in found["columns"] if column["name"] == "amount")
    assert (amount["before"]["max"], amount["after"]["max"], amount["differ"]) == (4.0, 6.0, 1)
    without = client.post(address("comparison-create", "totals"), {**changed, "keys": []}, format="json").json()
    assert without["rows"] is None
    near = client.post(address("comparison-create", "totals"), {**changed, "tolerance": 2}, format="json").json()
    assert near["rows"]["changed"] == 0


def test_the_rows_that_are_different_are_recorded(changed, owner, client_of):
    response = client_of(owner).post(address("difference-list", "totals"), changed, format="json")
    assert pl.read_ipc_stream(response.content).to_dicts() == [
        {"kind": "a", "amount": 6.0, "amount__before": 4.0, "__differs": ["amount"]}
    ]
    assert json.loads(response["X-Preview"]) == {"keys": ["kind"], "offset": 0, "datasets": ["totals"]}
    assert AuditEntry.objects.get(operation="difference_list").target == f"totals/{changed['before']}@prod"


def test_a_snapshot_is_only_read_where_it_belongs(changed, owner, client_of):
    client = client_of(owner)
    # The branch has never used the snapshot of prod.
    wrong = {**changed, "against": ""}
    assert client.post(address("comparison-create", "totals"), wrong, format="json").status_code == 404
    assert client.post(address("difference-list", "totals"), wrong, format="json").status_code == 404
    older = {"snapshot": changed["before"]}
    assert client.post(address("row-list", "totals"), older, format="json").status_code == 404
    assert client.get(address("snapshot-get", "totals", changed["before"], app="runs")).status_code == 404


def test_an_older_snapshot_is_opened(shop, changed, owner, inline, client_of):
    edit(shop, owner, "n: COUNT(*)", "n: 1 + COUNT(*)")
    build(shop, owner, inline)
    client, older = client_of(owner), changed["after"]
    snapshot = client.get(address("snapshot-get", "totals", older, app="runs")).json()
    assert (snapshot["fingerprint"], snapshot["rows"]) == (older, 2)
    assert [(column["name"], column["max"]) for column in snapshot["columns"]] == [
        ("kind", "b"),
        ("amount", 6.0),
        ("n", 2),
    ]
    body = {"snapshot": older, "sort": "kind"}
    rows = client.post(address("row-list", "totals"), body, format="json")
    assert pl.read_ipc_stream(rows.content)["n"].to_list() == [2, 1]
    chart = {"node": "totals", "snapshot": older, "kind": "bar", "x": "kind", "y": "n", "measure": "sum"}
    found = client.post(address("chart-create"), chart, format="json").json()
    assert [point["y"] for point in found["points"]] == [2, 1]
    refused = client.post(address("chart-create"), {**chart, "node": "", "query": "SELECT 1"}, format="json")
    assert refused.json()["errors"][0]["detail"] == "A query reads the current snapshots"
    for name in ("profile-get", "relation-list"):
        assert client.get(address(name, "totals"), {"env": "work", "snapshot": older}).status_code == 200


@pytest.mark.parametrize("name", ["data-change-list", "comparison-create", "difference-list"])
def test_both_environments_have_to_be_open(shop, changed, client_of, name):
    """Somebody who may see rows on branches sees none of prod."""
    analyst = UserFactory()
    BindingFactory(user=analyst, role_name="analyst", project=shop, environments="dev")
    client = client_of(analyst)
    if name == "data-change-list":
        refused = client.get(address(name))
    else:
        refused = client.post(address(name, "totals"), changed, format="json")
    scope = "dataset:preview" if name == "difference-list" else "dataset:read"
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, f"Missing scope {scope} in prod")


def test_a_viewer_compares_and_sees_no_rows(shop, changed, client_of):
    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop)
    client = client_of(viewer)
    assert client.post(address("comparison-create", "totals"), changed, format="json").status_code == 200
    refused = client.post(address("difference-list", "totals"), changed, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope dataset:preview")
