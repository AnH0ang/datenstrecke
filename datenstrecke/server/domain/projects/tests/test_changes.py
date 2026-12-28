import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.server.domain.projects.changes import change_get
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.work import PATH, save


async def test_the_change_lists_nodes_and_files(shop, owner):
    extra = "  copy:\n    type: sync\n    inputs: {data: totals}\n    outputs: {data: extra}\n\n  export:"
    await save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)").replace("  export:", extra))
    change = change_get("shop", "work")
    assert (change.ahead, change.behind) == (1, 0)
    assert [(node.node, node.role, node.type, node.status) for node in change.nodes] == [
        ("copy", "transform", "sync", "added"),
        ("extra", "dataset", "table", "added"),
        ("sum_up", "transform", "query", "changed"),
    ]
    assert [(file.path, file.status) for file in change.files] == [(PATH, "changed")]


async def test_an_unknown_branch_has_no_change(shop):
    for branch in ("nope", repositories.commit_get("shop", "work").id):
        with pytest.raises(ApplicationError, match="No branch"):
            change_get("shop", branch)
