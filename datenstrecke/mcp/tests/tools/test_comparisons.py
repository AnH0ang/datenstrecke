"""What an agent hears about the data that a branch changes, against the real API."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from datenstrecke.mcp.tools.comparisons import comparison_create, data_change_list
from datenstrecke.runs.models import Pointer
from datenstrecke.runs.tests.utils import build, edit

AGG = "agg: {amount: SUM(amount)}"


@pytest.fixture
def changed(shop, owner, inline):
    """The branch counts the orders as well, and adds something to every sum of `a`."""
    build(shop, owner, inline, environment="prod")
    edit(shop, owner, AGG, "agg: {amount: \"SUM(amount) + SUM(kind = 'a')\", n: COUNT(*)}")
    build(shop, owner, inline)


def test_an_agent_sees_what_a_branch_changes(api, changed):
    [totals, _] = data_change_list(api, "work")["changes"]
    assert (totals["dataset"], totals["rows_before"], totals["rows"]) == ("totals", 2, 2)
    assert totals["columns"] == [{"name": "n", "before": "", "after": "Int64"}]
    found = comparison_create(api, "totals", "work")
    assert found["compared"] == {"keys": ["kind"], "both": 2, "added": 0, "removed": 0, "changed": 1}
    [new, amount] = found["columns"]
    assert (new["name"], new["change"], new["statistics"]["type"]) == ("n", "new", "Int64")
    # Only the statistics that are not the same, so that the answer stays short.
    assert (amount["name"], amount["differs"], amount["before"]["max"], amount["after"]["max"]) == (
        "amount",
        1,
        4.0,
        6.0,
    )
    assert "nulls" not in amount["after"]
    assert (found["columns_the_same"], found["columns_left_out"]) == (1, 0)


def test_without_a_key_the_statistics_tell(api, changed):
    found = comparison_create(api, "totals", "work", keys=[])
    assert "compared" not in found
    assert [column["name"] for column in found["columns"]] == ["n", "amount"]
    assert "differs" not in found["columns"][1]


def test_the_answer_says_why_there_is_nothing_to_compare(api, shop, owner, inline):
    with pytest.raises(ToolError, match="not_found"):
        comparison_create(api, "nope", "work")
    assert "holds no snapshot" in comparison_create(api, "totals", "work")["reason"]
    build(shop, owner, inline)
    assert comparison_create(api, "totals", "work") == {"dataset": "totals", "new": True, "rows": 2}
    build(shop, owner, inline, environment="prod")
    assert comparison_create(api, "totals", "work")["reason"] == "The branch and main hold the same snapshot"
    assert Pointer.objects.filter(node="totals").count() == 2


def test_it_takes_the_scope_in_both_environments(api_with, changed):
    api = api_with(["project:read", "flow:read"])
    with pytest.raises(ToolError, match="Missing scope dataset:read"):
        data_change_list(api, "work")
