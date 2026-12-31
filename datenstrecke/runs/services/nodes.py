"""The execution of one step of a run, and what is recorded about it."""

import hashlib
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager

import structlog
from django.db import connection as database
from django.db import transaction
from django.utils import timezone

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.runtime import InfrastructureError
from datenstrecke.integrations.store import log_write, store_open
from datenstrecke.organizations.limits import limits_get
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.runs.executor import StepResult
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Run
from datenstrecke.runs.plan import Plan
from datenstrecke.runs.services.notifications import run_notify
from datenstrecke.runs.services.pointers import pointer_move
from datenstrecke.runs.services.runs import run_task
from datenstrecke.runs.services.snapshots import snapshots_record

logger = structlog.get_logger(__name__)


@contextmanager
def fingerprint_lock(*, project: Project, node: str, fingerprint: str, beat: Callable[[], None]) -> Generator[None]:
    """Two runs that need the same snapshots do not compute them twice. The second waits and reuses them."""
    digest = hashlib.blake2b(f"{project.id}/{node}/{fingerprint}".encode(), digest_size=8).digest()
    key = int.from_bytes(digest, "big", signed=True)
    waiting = False
    with database.cursor() as cursor:
        while True:
            cursor.execute("SELECT pg_try_advisory_lock(%s)", [key])
            if cursor.fetchone()[0]:  # type: ignore[index]
                break
            if not waiting:
                logger.info("step waits for the same snapshot in another run", project=project.slug, node=node)
                waiting = True
            beat()
            time.sleep(1)
        try:
            yield
        finally:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [key])


@transaction.atomic
def place_take(*, execution: NodeExecution) -> bool:
    """Whether one more step of an organisation may run now. If so, this one counts from here on."""
    organization, status = execution.run.project.organization, NodeExecution.Status
    limit = limits_get(organization=organization).steps
    if limit is None or execution.status == status.RUNNING:
        return True
    # Two workers that ask at once would both see the last free place.
    Organization.objects.select_for_update().get(id=organization.id)
    running = NodeExecution.objects.filter(
        run__project__organization=organization, run__status__in=Run.ACTIVE, status=status.RUNNING
    )
    if running.count() >= limit:
        return False
    NodeExecution.objects.filter(id=execution.id, status=status.QUEUED).update(status=status.RUNNING)
    return True


def node_execute(*, run_id: str, node: str, beat: Callable[[], None]) -> str:
    """Run one step in a subprocess and record what it left. Returns `good`, `failed` or `waiting`, or `busy` when its
    organisation runs as many steps as it may.

    Raises only when the infrastructure failed, so Temporal retries only that.
    """
    known = NodeExecution.objects.select_related("run__project__organization", "run__created_by")
    execution = known.get(run_id=run_id, node=node)
    run, project = execution.run, execution.run.project
    if not place_take(execution=execution):
        return "busy"
    # After an approval the step runs once more: it finds its snapshots, writes what lives outside and publishes.
    resumed = execution.status == NodeExecution.Status.WAITING
    data = {
        "status": NodeExecution.Status.RUNNING,
        "attempts": execution.attempts + 1,
        "started_at": execution.started_at or timezone.now(),
    }
    model_update(instance=execution, fields=[*data], data=data)
    log = logger.bind(run=run_id, project=project.slug, node=node, attempt=execution.attempts)
    store, number = store_open(project.folder), execution.attempts * 1_000_000

    def output(text: str) -> None:
        nonlocal number
        number += 1
        log_write(store, run_id, node, number, text)

    if resumed:
        output("Approved\n")
    elif execution.attempts > 1:
        output(f"Attempt {execution.attempts}\n")
    plan = Plan.model_validate(run.plan)
    step = plan.step(node)
    with fingerprint_lock(project=project, node=node, fingerprint=step.fingerprint, beat=beat):
        # Also a forced build finds only its own snapshots here, from an attempt before: it has a new fingerprint.
        if all(store.manifest_get(dataset, step.fingerprint) for dataset in step.stored):
            step.action = "reuse"
        try:
            answer = run_task(
                run=run, task="node", beat=beat, output=output, node=node, plan=plan.model_dump(mode="json")
            )
            result = StepResult.model_validate(answer)
        except ApplicationError as error:
            result = StepResult(node=node, status="failed", error=error.message)
        except InfrastructureError as error:
            result = StepResult(node=node, status="failed", error=str(error), retryable=True)
    if result.error:
        output(f"{result.error}\n")
    if result.retryable:
        log.warning("step attempt failed", error=result.error)
        raise InfrastructureError(result.error)
    if resumed and result.status == "reused" and execution.action == NodeExecution.Action.BUILD:
        result.status = "built"
    outcome = node_record(execution=execution, result=result, stored=step.stored)
    # An error of project code can quote data, so its text stays in the log of the run.
    log.info("step finished", status=result.status, rows=result.rows, duration=round(result.duration, 2))
    return outcome


@transaction.atomic
def node_record(*, execution: NodeExecution, result: StepResult, stored: list[str]) -> str:
    """Record the snapshots and check results of a step, and move the pointers of its datasets together."""
    run, fingerprint = execution.run, execution.fingerprint
    snapshots = snapshots_record(run=run, datasets=stored, fingerprint=fingerprint)
    run.check_results.filter(node__in=execution.outputs).delete()
    for check in result.checks:
        # The history in the store holds the drift of every column.
        known = check.model_dump(exclude={"about", "columns"})
        values = {**known, "label": check.label[:500], "detail": check.detail[:500]}
        found = CheckResult(
            project=run.project, environment=run.environment, fingerprint=fingerprint, run=run, **values
        )
        found.full_clean()
        found.save()
    data = {
        "status": result.status,
        "rows": result.rows,
        "peak_memory": result.peak_memory,
        "error": result.error,
        "finished_at": None if result.status == "waiting" else timezone.now(),
    }
    model_update(instance=execution, fields=[*data], data=data)
    if result.status == "waiting":
        for dataset in {check.node for check in result.checks if check.status == "waiting"}:
            Approval.objects.update_or_create(
                run=run, node=dataset, defaults={"fingerprint": fingerprint, "status": Approval.Status.WAITING}
            )
            transaction.on_commit(lambda dataset=dataset: run_notify(run=run, event="approval_waiting", node=dataset))
        return "waiting"
    if result.status not in ("built", "reused") or len(snapshots) < len(stored):
        return "failed"
    approval = run.approvals.filter(node__in=execution.outputs, status=Approval.Status.APPROVED).first()
    actor = (approval and approval.decided_by) or run.created_by
    for snapshot in snapshots:
        pointer_move(project=run.project, environment=run.environment, snapshot=snapshot, actor=actor)
    return "good"


def node_fail(*, run_id: str, node: str, error: str) -> None:
    """The infrastructure failed more often than the step may be retried."""
    NodeExecution.objects.filter(run_id=run_id, node=node).update(
        status=NodeExecution.Status.FAILED, error=error, finished_at=timezone.now()
    )
    logger.error("step failed after its last attempt", run=run_id, node=node, error=error)
