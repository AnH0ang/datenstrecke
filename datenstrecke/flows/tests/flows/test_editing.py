import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.conftest import FLOW
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.runs.tests.utils import build, edit

pytestmark = pytest.mark.django_db


def test_unsaved_edits_can_be_checked_and_previewed(shop, owner, inline, client_of):
    client = client_of(owner)
    overrides = {"flows/main.yaml": FLOW.replace("SUM(amount)", "SUM(amuont)")}
    checked = client.post(
        reverse("api:flows:check-run", args=["shop"], query={"env": "work"}), {"overrides": overrides}, format="json"
    ).json()
    assert checked["diagnostics"][0]["message"] == "Column amuont not found. Did you mean amount?"
    assert (checked["diagnostics"][0]["node"], checked["diagnostics"][0]["line"]) == ("sum_up", 22)
    overrides = {"flows/main.yaml": FLOW.replace("SUM(amount)", "MAX(amount)")}
    assert checked["schemas"]["orders"] == {"id": "Int64", "kind": "String", "amount": "Float64"}
    body = {"node": "sum_up", "ops": 1, "overrides": overrides}
    response = client.post(
        reverse("api:flows:preview-create", args=["shop"], query={"env": "work"}), body, format="json"
    )
    assert sorted(pl.read_ipc_stream(response.content)["amount"]) == [2.0, 3.0]
    refused = {"node": "totals", "overrides": {"steps/x.py": "import os"}}
    assert (
        client.post(
            reverse("api:flows:preview-create", args=["shop"], query={"env": "work"}), refused, format="json"
        ).status_code
        == 400
    )


def test_the_state_of_the_graph_has_reasons(shop, owner, inline, client_of):
    build(shop, owner, inline)
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    checked = (
        client_of(owner)
        .post(reverse("api:flows:check-run", args=["shop"], query={"env": "work"}), {}, format="json")
        .json()
    )
    assert (checked["steps"]["sum_up"]["reason"], checked["steps"]["sum_up"]["outputs"]) == (
        "definition changed",
        ["totals"],
    )
    assert checked["steps"]["export"]["reason"] == "upstream rebuilt: totals"


def test_flow_tests_run_on_the_server(shop, owner, inline, client_of):
    files = [
        FileWrite(
            "tests/main.yaml", "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n"
        ),
        FileWrite("tests/in.csv", "id,kind,amount\n1,a,1.0\n2,a,2.0\n"),
        FileWrite("tests/out.csv", "kind,amount\na,4.0\n"),
    ]
    commit_create(project=shop, branch="work", message="Test", files=files, actor=owner)
    found = client_of(owner).post(reverse("api:flows:test-run", args=["shop"], query={"env": "work"})).json()["tests"]
    assert [(item["name"], item["transform"], item["passed"]) for item in found] == [("sums", "sum_up", False)]
