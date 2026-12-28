"""Builds with the engine in a process of its own, as on a worker. The other tests run it in theirs."""

import pytest

from datenstrecke.engine.executor import plan_run
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import plan_create
from datenstrecke.server.integrations import repositories
from datenstrecke.server.tests.work import build, statuses, steps_of


@pytest.fixture
def engine() -> None:
    """Takes the place of the fixture that keeps the engine in this process."""


async def test_server_and_command_line_agree(shop, owner, inline, tmp_path, db_session):
    """Executor parity: the same files give the same statuses and fingerprints on both sides."""
    run = await build(db_session, shop, owner, inline)
    root = tmp_path / "shop"
    for path, text in repositories.files_read("shop", "work").items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    (root / "connections.yaml").write_text(f"files: {{type: local, root: {shop.data_folder / 'files'}}}\n")
    local = LocalProject(root, "work")
    workspace = local.workspace()
    plan = plan_create(workspace, [])
    results = plan_run(workspace, plan, publish=local.publish)
    assert {result.node: result.status for result in results} == await statuses(db_session, run)
    fingerprints = {name: step.fingerprint for name, step in (await steps_of(db_session, run)).items()}
    assert {step.node: step.fingerprint for step in plan.steps} == fingerprints


async def test_an_error_in_a_step_is_explained(shop, owner, inline, db_session):
    (shop.data_folder / "files/orders.parquet").write_bytes(b"not parquet")
    run = await build(db_session, shop, owner, inline)
    assert run.status == "failed"
    assert (await steps_of(db_session, run))["sum_up"].error
