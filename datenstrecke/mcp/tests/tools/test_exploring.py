"""What an agent does to answer a question about the data, against the real API."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from datenstrecke.conftest import FLOW
from datenstrecke.mcp.tools.datasets import dataset_get, dataset_list
from datenstrecke.mcp.tools.explorations import Filter, profile_get, query_run, relation_list, row_list
from datenstrecke.mcp.tools.flows import graph_get
from datenstrecke.projects.tests.utils import save


def test_rows_are_filtered_sorted_and_paged(api, inline):
    found = row_list(api, "orders", "work", [Filter(column="kind", op="eq", value="a")], "amount", descending=True)
    assert (found["total"], found["rows"]) == (2, [[3, "a", 3.0], [1, "a", 1.0]])
    assert row_list(api, "orders", "work", offset=2)["rows"] == [[3, "a", 3.0]]
    with pytest.raises(ToolError, match="nothing"):
        row_list(api, "orders", "work", sort="nothing")


def test_a_query_runs_over_the_datasets(api, inline):
    found = query_run(api, "SELECT kind, SUM(amount) AS amount FROM orders GROUP BY kind ORDER BY kind", "work", rows=1)
    assert found == {"total": 2, "columns": {"kind": "String", "amount": "Float64"}, "rows": [["a", 4.0]]}
    with pytest.raises(ToolError, match="no files"):
        query_run(api, "SELECT * FROM 'other.csv'", "work")


def test_columns_are_described_and_compared(api, inline):
    profile = profile_get(api, "orders", "work")
    amount = next(column for column in profile["columns"] if column["name"] == "amount")
    assert (profile["rows"], amount["median"], amount["outliers"]) == (3, 2.0, 0)
    relations = relation_list(api, "orders", "work", target="amount")["relations"]
    assert [(relation["b"], relation["value"]) for relation in relations] == [("id", 1.0), ("kind", 0.0)]


def test_statistics_need_no_scope_for_rows(api_with, inline):
    api = api_with(["project:read", "dataset:read"])
    assert profile_get(api, "orders", "work")["rows"] == 3
    with pytest.raises(ToolError, match="Missing scope dataset:preview"):
        query_run(api, "SELECT * FROM orders", "work")


def test_datasets_are_found_by_their_labels(api, shop, owner):
    labels = "  totals:\n    owner: Anna\n    tags: [money, daily]\n    trust: certified\n    max_age: 26h\n"
    old = "  orders:\n    trust: deprecated\n    instead: totals\n"
    save(shop, owner, FLOW.replace("  totals:\n", labels).replace("  orders:\n", old))

    def names(**filters):
        return [dataset["node"] for dataset in dataset_list(api, "work", **filters)["datasets"]]

    assert len(names()) == 3
    assert names(owner="Anna") == names(tag="daily") == names(trust="certified") == ["totals"]
    assert names(tag="nope") == []
    found = dataset_get(api, "orders", "work")
    assert (found["trust"], found["instead"]) == ("deprecated", "totals")
    assert dataset_get(api, "totals", "work")["max_age"] == "26h"
    assert "outdated" not in dataset_get(api, "totals", "work")
    node = next(node for node in graph_get(api, "work")["nodes"] if node["node"] == "totals")
    assert (node["owner"], node["tags"], node["trust"]) == ("Anna", ["money", "daily"], "certified")
