"""Builds with the engine in a process of its own, as on a worker. The other tests run it in theirs."""

import pytest

from datenstrecke.projects import repositories
from datenstrecke.projects.local import LocalProject
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.executor import plan_run
from datenstrecke.runs.plan import plan_create
from datenstrecke.runs.tests.utils import build, statuses

pytestmark = pytest.mark.django_db


@pytest.fixture
def engine() -> None:
    """Takes the place of the fixture that keeps the engine in this process."""


def test_server_and_command_line_agree(shop, owner, inline, tmp_path):
    """Executor parity: the same files give the same statuses and fingerprints on both sides."""
    run = build(shop, owner, inline)
    root = tmp_path / "shop"
    for path, text in repositories.files_read(folder_of("shop"), "work").items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    (root / "connections.yaml").write_text(f"files: {{type: local, root: {shop.data_folder / 'files'}}}\n")
    local = LocalProject(root, "work")
    workspace = local.workspace()
    plan = plan_create(workspace, [])
    results = plan_run(workspace, plan, publish=local.publish)
    assert {result.node: result.status for result in results} == statuses(run)
    assert {step.node: step.fingerprint for step in plan.steps} == dict(run.nodes.values_list("node", "fingerprint"))


def test_an_error_in_a_step_is_explained(shop, owner, inline):
    (shop.data_folder / "files/orders.parquet").write_bytes(b"not parquet")
    run = build(shop, owner, inline)
    assert run.status == "failed"
    assert run.nodes.get(node="sum_up").error
