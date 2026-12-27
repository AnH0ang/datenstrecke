from datenstrecke.conftest import FLOW
from datenstrecke.projects.selectors.changes import change_get
from datenstrecke.projects.tests.utils import PATH, save


def test_the_change_lists_nodes_and_files(shop, owner):
    extra = "  copy:\n    type: sync\n    inputs: {data: totals}\n    outputs: {data: extra}\n\n  export:"
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)").replace("  export:", extra))
    change = change_get(project=shop, branch="work")
    assert (change.ahead, change.behind) == (1, 0)
    assert [(node.node, node.role, node.type, node.status) for node in change.nodes] == [
        ("copy", "transform", "sync", "added"),
        ("extra", "dataset", "table", "added"),
        ("sum_up", "transform", "query", "changed"),
    ]
    assert [file.path for file in change.files] == [PATH]
