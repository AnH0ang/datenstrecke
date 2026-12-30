import asyncio
from unittest.mock import AsyncMock

from temporalio import workflow
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner

from datenstrecke.integrations import temporal


def test_a_worker_accepts_every_workflow(monkeypatch):
    """Temporal's worker validates each workflow in its sandbox before it starts. Everything after that needs a
    server."""
    accepted = []

    def worker(client, *, workflows, workflow_runner=None, **options):
        runner = workflow_runner or SandboxedWorkflowRunner()
        for definition in map(workflow._Definition.must_from_class, workflows):
            runner.prepare_workflow(definition)
            accepted.append(definition.name)
        # The error of a workflow is reported from inside of the sandbox, where the SDK cannot be loaded again.
        assert "sentry_sdk" in runner.restrictions.passthrough_modules
        return AsyncMock()

    monkeypatch.setattr(temporal.Client, "connect", AsyncMock())
    monkeypatch.setattr(temporal, "Worker", worker)
    asyncio.run(temporal.worker_run(pool=temporal.DEFAULT))
    assert {"task", "build", "report", "notebook", "packages", "release"} <= set(accepted)
