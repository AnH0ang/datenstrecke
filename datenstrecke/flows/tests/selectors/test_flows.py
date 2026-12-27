import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.selectors import code_get, graph_get, lineage_get, overrides_check
from datenstrecke.projects.selectors.projects import definition_get


def test_the_graph_shows_datasets_and_transforms(shop):
    graph = graph_get(project=shop, ref="work")
    assert {node["node"]: (node["role"], node["needs"]) for node in graph["nodes"]} == {
        "orders": ("dataset", []),
        "totals": ("dataset", ["sum_up"]),
        "out": ("dataset", ["export"]),
        "sum_up": ("transform", ["orders"]),
        "export": ("transform", ["totals"]),
    }
    assert graph["diagnostics"] == []


def test_lineage_goes_both_ways(shop):
    definition = definition_get(project=shop, ref="work")
    assert lineage_get(definition=definition, node="totals") == {"upstream": ["orders"], "downstream": ["out"]}


def test_a_transform_reads_as_code(shop):
    code = code_get(project=shop, environment="work", node="sum_up", overrides={})
    assert "SUM(amount)" in code
    unsaved: dict[str, str] = {"flows/main.yaml": FLOW.replace("SUM(amount)", "MAX(amount)")}
    assert "MAX(amount)" in code_get(project=shop, environment="work", node="sum_up", overrides=unsaved)
    with pytest.raises(ApplicationError, match="has errors"):
        code_get(project=shop, environment="work", node="nope", overrides={})


@pytest.mark.parametrize("path", ["steps/x.py", "pyproject.toml", "flows/x.py"])
def test_unsaved_text_never_replaces_code(shop, path):
    with pytest.raises(ApplicationError, match="Only flows and the manifest"):
        overrides_check({path: ""})
    with pytest.raises(ApplicationError, match="Only flows and the manifest"):
        code_get(project=shop, environment="work", node="sum_up", overrides={path: ""})
