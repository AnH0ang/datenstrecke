from click.testing import CliRunner

from datenstrecke.server import worker
from datenstrecke.server.cli import document


def test_the_document_is_written_to_a_file(tmp_path):
    done = CliRunner().invoke(document, [str(tmp_path / "openapi.yaml")])
    assert done.exit_code == 0, done.output
    assert (tmp_path / "openapi.yaml").read_text().startswith("info:")


async def test_a_worker_knows_every_workflow_and_activity(monkeypatch):
    """Runs that are going on, and the schedules, know them by these names. They must not change."""
    served = {}

    async def worker_run(**values):
        served.update(values)

    async def nothing():
        return None

    monkeypatch.setattr(worker, "worker_run", worker_run)
    monkeypatch.setattr(worker, "environments_warm", nothing)
    monkeypatch.setattr(worker, "retention_schedule", nothing)
    for pool in ("interactive", "default"):
        await worker.pool_serve(pool)
        assert served["pool"] == pool
    names = {workflow.__temporal_workflow_definition.name for workflow in served["workflows"]}
    assert names == {"build", "trigger", "retention", "task", "notebook"}
    assert {activity.__name__ for activity in served["activities"]} == {
        "run_plan", "node_execute", "node_fail", "approval_apply", "run_finish", "trigger_fire", "snapshots_collect",
        "task_execute", "notebook_serve",
    }  # fmt: skip
