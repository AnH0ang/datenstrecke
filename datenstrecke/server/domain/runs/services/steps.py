"""The execution of one step of a run, and what is recorded about it."""

import hashlib
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload

from datenstrecke.engine.executor import StepResult
from datenstrecke.engine.plan import Plan
from datenstrecke.server import config
from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.runs.services.notifications import run_notify
from datenstrecke.server.domain.runs.services.pointers import PointerService
from datenstrecke.server.domain.runs.services.runs import run_task
from datenstrecke.server.domain.runs.services.snapshots import SnapshotService
from datenstrecke.server.integrations.runtime import InfrastructureError
from datenstrecke.server.integrations.store import log_write, store_open
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def fingerprint_lock(project: m.Project, node: str, fingerprint: str) -> AsyncGenerator[None]:
    """Two runs that need the same snapshots do not compute them twice. The second waits and reuses them."""
    digest = hashlib.blake2b(f"{project.id}/{node}/{fingerprint}".encode(), digest_size=8).digest()
    key = int.from_bytes(digest, "big", signed=True)
    # The lock belongs to its connection, so it has one of its own.
    async with config.alchemy.direct.connect() as connection:
        if not await connection.scalar(select(func.pg_try_advisory_lock(key))):
            logger.info("step waits for the same snapshot in another run", project=project.slug, node=node)
            await connection.execute(select(func.pg_advisory_lock(key)))
        try:
            yield
        finally:
            await connection.execute(select(func.pg_advisory_unlock(key)))


class StepService(BaseService[m.NodeExecution], model=m.NodeExecution):
    async def execute(self, run_id: UUID, node: str) -> str:
        """Run one step in a process of its own and record what it left. Returns `good`, `failed` or `waiting`.

        Raises only when the infrastructure failed, so Temporal retries only that.
        """
        run = joinedload(m.NodeExecution.run)
        execution = await self.get_one(
            run_id=run_id,
            node=node,
            load=[run.joinedload(m.Run.project), run.joinedload(m.Run.created_by), run.undefer(m.Run.plan)],
        )
        project = execution.run.project
        # After an approval the step runs once more: it finds its snapshots, writes what lives outside and publishes.
        resumed = execution.status == "waiting"
        execution.status, execution.attempts = "running", execution.attempts + 1
        execution.started_at = execution.started_at or now()
        await self.session.commit()
        log = logger.bind(run=str(run_id), project=project.slug, node=node, attempt=execution.attempts)
        result, stored = await self.compute(execution, resumed=resumed)
        if result.retryable:
            log.warning("step attempt failed", error=result.error)
            raise InfrastructureError(result.error)
        if resumed and result.status == "reused" and execution.action == "build":
            result.status = "built"
        outcome = await self.record(execution, result, stored)
        await self.session.commit()
        # An error of project code can quote data, so its text stays in the log of the run.
        log.info("step finished", status=result.status, rows=result.rows, duration=round(result.duration, 2))
        return outcome

    async def compute(self, execution: m.NodeExecution, *, resumed: bool) -> tuple[StepResult, list[str]]:
        """What the engine says about a step, and the datasets that it stores."""
        run, node = execution.run, execution.node
        store, number = store_open(run.project.slug), execution.attempts * 1_000_000

        async def output(text: str) -> None:
            nonlocal number
            number += 1
            await sync_to_thread(log_write, store, str(run.id), node, number, text)

        if resumed:
            await output("Approved\n")
        elif execution.attempts > 1:
            await output(f"Attempt {execution.attempts}\n")
        plan = Plan.model_validate(run.plan)
        step = plan.step(node)
        async with fingerprint_lock(run.project, node, step.fingerprint):
            if resumed or not plan.forced(node):
                found = [await sync_to_thread(store.manifest_get, name, step.fingerprint) for name in step.stored]
                if all(found):
                    step.action = "reuse"
            try:
                answer = await run_task(self.session, run, "node", output, node=node, plan=plan.model_dump(mode="json"))
                result = StepResult.model_validate(answer)
            except ApplicationError as error:
                result = StepResult(node=node, status="failed", error=error.message)
            except InfrastructureError as error:
                result = StepResult(node=node, status="failed", error=str(error), retryable=True)
        if result.error:
            await output(f"{result.error}\n")
        return result, step.stored

    async def record(self, execution: m.NodeExecution, result: StepResult, stored: list[str]) -> str:
        """Record the snapshots and check results of a step, and move the pointers of its datasets together."""
        run, fingerprint = execution.run, execution.fingerprint
        snapshots = await SnapshotService(self.session).record(run, stored, fingerprint)
        await self.checks_record(execution, result)
        execution.status, execution.error = result.status, result.error
        execution.rows, execution.peak_memory = result.rows, result.peak_memory
        execution.finished_at = None if result.status == "waiting" else now()
        await self.session.flush()
        if result.status == "waiting":
            for dataset in {check.node for check in result.checks if check.status == "waiting"}:
                await self.approval_ask(run, dataset, fingerprint)
            return "waiting"
        if result.status not in ("built", "reused") or len(snapshots) < len(stored):
            return "failed"
        approver = await self.session.scalar(
            select(m.User)
            .join(m.Approval, m.Approval.decided_by_id == m.User.id)
            .where(
                m.Approval.run_id == run.id,
                m.Approval.node.in_(execution.outputs),
                m.Approval.status == "approved",
            )
            .limit(1)
        )
        pointers = PointerService(self.session)
        for snapshot in snapshots:
            await pointers.move(run.project, run.environment, snapshot, approver or run.created_by)
        return "good"

    async def checks_record(self, execution: m.NodeExecution, result: StepResult) -> None:
        run = execution.run
        await self.session.execute(
            delete(m.CheckResult).where(m.CheckResult.run_id == run.id, m.CheckResult.node.in_(execution.outputs))
        )
        self.session.add_all(
            m.CheckResult(
                project_id=run.project_id,
                environment=run.environment,
                fingerprint=execution.fingerprint,
                run_id=run.id,
                **{**check.model_dump(), "label": check.label[:500], "detail": check.detail[:500]},
            )
            for check in result.checks
        )
        await self.session.flush()

    async def approval_ask(self, run: m.Run, dataset: str, fingerprint: str) -> None:
        values = {"fingerprint": fingerprint, "status": "waiting"}
        await self.session.execute(
            insert(m.Approval)
            .values(run_id=run.id, node=dataset, **values)
            .on_conflict_do_update(constraint="approval_node", set_={**values, "updated_at": now()})
            .execution_options(synchronize_session=False)
        )
        self.session.after_commit(lambda: run_notify(self.session, run, "approval_waiting", dataset))

    async def fail(self, run_id: UUID, node: str, error: str) -> None:
        """The infrastructure failed more often than the step may be retried."""
        execution = await self.get_one(run_id=run_id, node=node)
        execution.status, execution.error, execution.finished_at = "failed", error, now()
        await self.session.flush()
        logger.error("step failed after its last attempt", run=str(run_id), node=node, error=error)
