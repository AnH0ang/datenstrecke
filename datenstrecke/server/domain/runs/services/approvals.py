"""Decisions of people about the new snapshots of datasets."""

from uuid import UUID

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from datenstrecke.engine.checks import CheckResult as EngineCheck
from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.runs.schemas import ApprovalInput
from datenstrecke.server.integrations import temporal
from datenstrecke.server.integrations.store import store_open
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


class ApprovalService(BaseService[m.Approval], model=m.Approval):
    async def decide(self, run: m.Run, node: str, data: ApprovalInput, *, actor: m.User) -> m.Approval:
        """Record what a person decided about the new snapshot of a dataset, and tell the run."""
        approval = await self.session.scalar(
            select(m.Approval)
            .where(m.Approval.run_id == run.id, m.Approval.node == node, m.Approval.status == "waiting")
            .with_for_update()
        )
        if approval is None:
            raise ApplicationError(f"{node} does not wait for an approval", code="not_waiting")
        approval.status = "approved" if data.approve else "rejected"
        approval.comment, approval.decided_by_id, approval.decided_at = data.comment, actor.id, now()
        step = await self.session.scalar(
            select(m.NodeExecution.node).where(
                m.NodeExecution.run_id == run.id, m.NodeExecution.outputs.contains([node])
            )
        )
        # The workflow reads the decision from the database, so it is told only after the commit.
        await self.session.commit()
        try:
            await temporal.workflow_signal(str(run.id), "decide", step)
        except ApplicationError:
            approval.status = "expired"
            await self.session.commit()
            raise
        return approval

    async def apply(self, run_id: UUID, node: str) -> str:
        """Take the decisions about the datasets of a step. Returns `approved`, `failed` or `waiting`.

        An approved step runs once more, which publishes its snapshots. A rejected one fails.
        """
        execution = await self.session.scalar(
            select(m.NodeExecution)
            .where(m.NodeExecution.run_id == run_id, m.NodeExecution.node == node)
            .options(joinedload(m.NodeExecution.run).joinedload(m.Run.project))
        )
        assert execution
        slug = execution.run.project.slug
        approvals = await self.get_many(
            m.Approval.run_id == run_id,
            m.Approval.node.in_(execution.outputs),
            load=[joinedload(m.Approval.decided_by)],
        )
        if any(approval.status == "waiting" for approval in approvals):
            return "waiting"
        for approval in approvals:
            await self.checks_settle(approval, slug, execution.fingerprint)
        rejected = next((approval for approval in approvals if not approval.approved), None)
        logger.info("approval applied", run=str(run_id), project=slug, node=node, approved=rejected is None)
        if rejected is None:
            return "approved"
        comment = f": {rejected.comment}" if rejected.comment else ""
        execution.status, execution.finished_at = "failed", now()
        execution.error = f"{rejected.node} rejected by {rejected.decider}{comment}"
        await self.session.flush()
        return "failed"

    async def checks_settle(self, approval: m.Approval, slug: str, fingerprint: str) -> None:
        """What a person decided is the result of the checks that asked for it."""
        found = await self.session.scalars(
            select(m.CheckResult).where(
                m.CheckResult.run_id == approval.run_id,
                m.CheckResult.node == approval.node,
                m.CheckResult.type == "approval",
                m.CheckResult.status == "waiting",
            )
        )
        checks = list(found)
        for check in checks:
            check.status = "passed" if approval.approved else "failed"
            check.detail = f"{approval.status} by {approval.decider}"[:500]
        await self.session.flush()
        if approval.approved:
            # The decision stays with the snapshot, so nobody is asked twice.
            results = [EngineCheck.model_validate(check, from_attributes=True) for check in checks]
            await sync_to_thread(store_open(slug).checks_put, approval.node, fingerprint, results)
