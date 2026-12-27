"""Decisions of people about the new snapshots of datasets."""

import structlog
from django.db import transaction
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.checks import CheckResult as EngineCheck
from datenstrecke.integrations import temporal
from datenstrecke.integrations.store import store_open
from datenstrecke.runs.models import Approval, NodeExecution, Run
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def approval_decide(*, run: Run, node: str, approve: bool, comment: str, actor: User) -> Approval:
    """Record what a person decided about the new snapshot of a dataset, and tell the run."""
    with transaction.atomic():
        approval = Approval.objects.select_for_update().filter(run=run, node=node, status="waiting").first()
        if approval is None:
            raise ApplicationError(f"{node} does not wait for an approval", code="not_waiting")
        approval.status = Approval.Status.APPROVED if approve else Approval.Status.REJECTED
        approval.comment, approval.decided_by, approval.decided_at = comment, actor, timezone.now()
        approval.save()
    # The workflow reads the decision from the database, so it is told only after the commit.
    step = run.nodes.get(outputs__contains=[node])
    try:
        temporal.workflow_signal(str(run.id), "decide", step.node)
    except ApplicationError:
        approval.status = Approval.Status.EXPIRED
        approval.save()
        raise
    return approval


@transaction.atomic
def approval_apply(*, run_id: str, node: str) -> str:
    """Take the decisions about the datasets of a step. Returns `approved`, `failed` or `waiting`.

    An approved step runs once more, which publishes its snapshots. A rejected one fails.
    """
    execution = NodeExecution.objects.select_related("run__project").get(run_id=run_id, node=node)
    run = execution.run
    approvals = list(run.approvals.select_related("decided_by").filter(node__in=execution.outputs))
    if any(approval.status == Approval.Status.WAITING for approval in approvals):
        return "waiting"
    for approval in approvals:
        checks = run.check_results.filter(node=approval.node, type="approval", status="waiting")
        for check in checks:
            check.status = "passed" if approval.approved else "failed"
            check.detail = f"{approval.status} by {approval.decider}"
            check.save()
        if approval.approved:
            # The decision stays with the snapshot, so nobody is asked twice.
            results = [EngineCheck.model_validate(check, from_attributes=True) for check in checks]
            store_open(run.project.slug).checks_put(approval.node, execution.fingerprint, results)
    rejected = next((approval for approval in approvals if not approval.approved), None)
    logger.info("approval applied", run=run_id, project=run.project.slug, node=node, approved=rejected is None)
    if rejected is None:
        return "approved"
    comment = f": {rejected.comment}" if rejected.comment else ""
    execution.status = NodeExecution.Status.FAILED
    execution.error = f"{rejected.node} rejected by {rejected.decider}{comment}"
    execution.finished_at = timezone.now()
    execution.save()
    return "failed"
