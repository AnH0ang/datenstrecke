"""What an agent does to change a flow, against the real API."""

import polars as pl
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from datenstrecke.mcp.tools import flows
from datenstrecke.mcp.tools.branches import branch_create, branch_publish, branch_update, change_get, merge_request_set
from datenstrecke.mcp.tools.files import FileEdit, commit_create, file_get, file_list
from datenstrecke.mcp.tools.flows import (
    Sample,
    check_run,
    graph_get,
    plan_create,
    preview_create,
    profile_run,
    schema_get,
)
from datenstrecke.mcp.tools.projects import project_get
from datenstrecke.projects.tests.utils import save

FLOW = "flows/main.yaml"


def test_the_project_and_its_files(api):
    project = project_get(api)
    assert (project["slug"], {branch["name"] for branch in project["branches"]}) == ("shop", {"main", "work"})
    assert FLOW in [file["path"] for file in file_list(api)["files"]]
    graph = graph_get(api)
    assert graph["diagnostics"] == []
    assert {"node": "sum_up", "role": "transform", "flow": FLOW, "type": "query", "needs": ["orders"]} in graph["nodes"]


def test_the_rules_of_a_branch_come_with_the_project(api, shop, owner):
    assert "rules" not in project_get(api)
    save(shop, owner, "Amounts are in euros\n" * 1000, path="AGENTS.md", base=None)
    found = project_get(api, "work")
    assert found["rules"].startswith("Amounts are in euros")
    assert "file_get gives all" in found["rules_cut"]
    assert "rules" not in project_get(api, "main")
    # Without an answer about them, the agent still gets to know the project.
    unknown = project_get(api, "nope")
    assert (unknown["slug"], "No branch or commit nope" in unknown["rules_unknown"]) == ("shop", True)


def test_a_schema_is_read_in_parts(api):
    overview = schema_get(api)
    assert "GroupBy" in overview["parts"]
    assert overview["parts"]["Filter"] == "filter"
    assert "ChartItem" in schema_get(api, "report")["parts"]
    assert set(schema_get(api, parts=["GroupBy", "Grouping"])) == {"GroupBy", "Grouping"}
    with pytest.raises(ToolError, match="No part Nothing"):
        schema_get(api, parts=["Nothing"])


def test_an_edit_is_tried_saved_and_published(api, inline):
    branch_create(api, name="averages")
    file = file_get(api, FLOW, "averages")
    text = file["content"].replace("amount: SUM(amount)", "amount: AVG(amount), n: COUNT(*)")

    checked = check_run(api, "averages", {FLOW: text})
    assert checked["diagnostics"] == []
    assert list(checked["schemas"]["totals"]) == ["kind", "amount", "n"]
    assert checked["steps"]["sum_up"]["action"] == "build"
    preview = preview_create(api, "sum_up", "averages", files={FLOW: text})
    assert (list(preview["columns"]), preview["sampled"]) == (["kind", "amount", "n"], True)
    assert sorted(preview["rows"]) == [["a", 2.0, 2], ["b", 2.0, 1]]
    only_b = preview_create(
        api, "sum_up", "averages", files={FLOW: text}, sample=Sample(kind="filter", by="kind = 'b'")
    )
    assert only_b["rows"] == [["b", 2.0, 1]]

    edit = FileEdit(path=FLOW, content=text, base_hash=file["hash"])
    commit = commit_create(api, "averages", [edit], "Average the amounts")
    assert commit["changed"]
    assert commit["files"][0]["hash"] == file_get(api, FLOW, "averages")["hash"]
    with pytest.raises(ToolError, match="stale_file"):
        commit_create(api, "averages", [edit], "The same again")

    assert [step["node"] for step in plan_create(api, "averages", ["totals"])["steps"]] == ["orders", "sum_up"]
    change = change_get(api, "averages")
    assert "+          agg: {amount: AVG(amount), n: COUNT(*)}" in change["diffs"][FLOW]
    assert [node["node"] for node in change["nodes"]] == ["sum_up"]
    assert merge_request_set(api, "averages", "Average the amounts")["title"] == "Average the amounts"
    assert flows.test_run(api, "averages") == {"tests": []}
    branch_publish(api, "averages")
    assert "AVG(amount)" in file_get(api, FLOW)["content"]
    assert branch_update(api, "work")["commit"]


def test_a_profile_suggests_the_next_steps(api, shop, inline):
    pl.DataFrame({"kind": [" a", "b "], "amount": ["1", "2"], "id": [1, 2]}).write_parquet(
        shop.data_folder / "files/orders.parquet"
    )
    profile = profile_run(api, "orders", "work")
    ops = [suggestion["op"] for column in profile["columns"] for suggestion in column.get("suggestions", [])]
    assert profile["rows"] == 2
    assert {"cast": {"amount": "Int64"}} in ops


def test_a_file_that_is_stored_differently_comes_back(api):
    text = "datasets:\n    extra:\n        connection:   files\n        path: extra.parquet\n"
    stored = commit_create(api, "work", [FileEdit(path="flows/extra.yaml", content=text)], "Add a dataset")["files"][0]
    assert stored["content"] == file_get(api, "flows/extra.yaml", "work")["content"] != text


def test_a_broken_file_is_refused_with_its_line(api):
    text = "transforms:\n  a:\n    type: nothing\n"
    with pytest.raises(ToolError, match=r"invalid_definition: flows/broken.yaml:\d+"):
        commit_create(api, "work", [FileEdit(path="flows/broken.yaml", content=text)], "Break it")


def test_the_scopes_of_the_token_decide(api_with):
    api = api_with(["project:read", "flow:read"])
    assert file_get(api, FLOW)["path"] == FLOW
    with pytest.raises(ToolError, match="Missing scope flow:write"):
        commit_create(api, "work", [FileEdit(path=FLOW, content=None)], "Delete the flow")
    with pytest.raises(ToolError, match="Missing scope flow:publish"):
        branch_publish(api, "work")
