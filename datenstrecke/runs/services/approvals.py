"""Decisions of people about the new snapshots of datasets."""

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.checks import CheckResult as EngineCheck
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.integrations.store import store_open
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Run
from datenstrecke.runs.selectors.approvals import approval_needs_other
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def approval_decide(*, run: Run, node: str, approve: bool, comment: str, actor: User) -> Approval:
    """Record what a person decided about the new snapshot of a dataset, and tell the run."""
    with transaction.atomic():
        approval = (
            Approval.objects.select_for_update().filter(run=run, node=node, status=Approval.Status.WAITING).first()
        )
        if approval is None:
            raise ApplicationError(_("{node} does not wait for an approval"), code="not_waiting", values={"node": node})
        if approval_needs_other(run=run, user=actor):
            raise ApplicationError(_("A person who did not start the run has to decide"), code="own_run")
        data = {
            "status": Approval.Status.APPROVED if approve else Approval.Status.REJECTED,
            "comment": comment,
            "decided_by": actor,
            "decided_at": timezone.now(),
        }
        model_update(instance=approval, fields=[*data], data=data)
    # The workflow reads the decision from the database, so it is told only after the commit.
    step = run.nodes.get(outputs__contains=[node])
    try:
        temporal.workflow_signal(str(run.id), "decide", step.node)
    except ApplicationError:
        model_update(instance=approval, fields=["status"], data={"status": Approval.Status.EXPIRED})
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
        checks = run.check_results.filter(node=approval.node, type="approval", status=CheckResult.Status.WAITING)
        for check in checks:
            data = {
                "status": CheckResult.Status.PASSED if approval.approved else CheckResult.Status.FAILED,
                "detail": f"{approval.status} by {approval.decider}"[:500],
            }
            model_update(instance=check, fields=[*data], data=data)
        if approval.approved:
            # The decision stays with the snapshot, so nobody is asked twice.
            results = [EngineCheck.model_validate(check, from_attributes=True) for check in checks]
            store_open(run.project.slug).checks_put(approval.node, execution.fingerprint, results)
    rejected = next((approval for approval in approvals if not approval.approved), None)
    logger.info("approval applied", run=run_id, project=run.project.slug, node=node, approved=rejected is None)
    if rejected is None:
        return "approved"
    comment = f": {rejected.comment}" if rejected.comment else ""
    data = {
        "status": NodeExecution.Status.FAILED,
        "error": f"{rejected.node} rejected by {rejected.decider}{comment}",
        "finished_at": timezone.now(),
    }
    model_update(instance=execution, fields=[*data], data=data)
    return "failed"
