"""The life of a run: it is asked for, planned, executed step by step, and finished."""

import hashlib
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import structlog
from django.db import connection as database
from django.db import transaction
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.durations import duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.executor import StepResult
from datenstrecke.engine.plan import Plan, targets_resolve
from datenstrecke.integrations import temporal
from datenstrecke.integrations.runtime import InfrastructureError, runtime_run
from datenstrecke.integrations.store import log_write, store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors import definition_get, environment_commit
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Run, Snapshot
from datenstrecke.runs.notifications import notify
from datenstrecke.runs.payloads import payload_build
from datenstrecke.runs.pointers import pointer_move
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Step:
    """What the workflow knows about a step: names and times, never data."""

    node: str
    needs: list[str]
    pool: str
    retries: int
    timeout: float


@transaction.atomic
def run_create(
    *,
    project: Project,
    environment: str,
    actor: User,
    targets: list[str] | None = None,
    include: list[str] | None = None,
    force: bool = False,
    params: dict[str, Any] | None = None,
    run_date: date | None = None,
    trigger: str = "",
) -> Run:
    """Ask for a build. `include` names what is otherwise run only on request."""
    commit = environment_commit(project=project, environment=environment)
    definition = definition_get(project=project, ref=commit)
    if definition.errors:
        first = definition.errors[0]
        raise ApplicationError(f"{first.file}:{first.line}: {first.message}", code="invalid_definition")
    chosen = targets or []
    try:
        if include:
            chosen = [*targets_resolve(definition, chosen), *include]
        targets_resolve(definition, chosen)
        if definition.manifest:
            definition.manifest.values(environment, params or {})
    except (DefinitionError, ValueError) as error:
        raise ApplicationError(str(error), code="invalid_request") from error
    run = Run(
        project=project,
        environment=environment,
        commit=commit,
        targets=list(dict.fromkeys(chosen)),
        params=params or {},
        run_date=run_date or timezone.localdate(),
        force=force,
        trigger=trigger,
        created_by=actor,
    )
    run.full_clean()
    run.save()
    if not trigger:
        transaction.on_commit(lambda: run_start(run=run))
    return run


def run_start(*, run: Run) -> None:
    try:
        temporal.workflow_start("build", str(run.id), id=str(run.id))
    except ApplicationError as error:
        Run.objects.filter(id=run.id).update(status="failed", error=error.message, finished_at=timezone.now())
        logger.error("run could not be started", run=str(run.id), project=run.project.slug, error=error.message)
        raise
    logger.info("run started", run=str(run.id), project=run.project.slug, environment=run.environment)


def run_cancel(*, run: Run) -> Run:
    if run.status not in Run.ACTIVE:
        raise ApplicationError("The run has already ended", code="run_ended")
    temporal.workflow_cancel(str(run.id))
    return run


def run_task(
    run: Run, task: str, beat: Callable[[], None], output: Callable[[str], None] = lambda text: None, **values: Any
) -> dict[str, Any]:
    """Run one task of the engine with the files, the parameters and the connections of a run."""
    payload, secrets = payload_build(
        project=run.project,
        environment=run.environment,
        commit=run.commit,
        run_date=run.run_date.isoformat(),
        params=run.params,
        targets=run.targets,
        force=run.force,
        task=task,
        **values,
    )
    checkout = repositories.checkout(run.project.slug, run.commit)
    return runtime_run(checkout=checkout, payload=payload, secrets=secrets, beat=beat, output=output)


# ------------------------------------------------------------------ the activities of the workflow


def run_plan(*, run_id: str, beat: Callable[[], None]) -> list[Step]:
    """Compute and store the plan. Returns the steps that have something to do."""
    run = Run.objects.select_related("project").get(id=run_id)
    run.status, run.started_at = Run.Status.RUNNING, run.started_at or timezone.now()
    run.save()
    log = logger.bind(run=run_id, project=run.project.slug, environment=run.environment)
    try:
        plan = Plan.model_validate(run_task(run, "plan", beat))
    except ApplicationError as error:
        run.status, run.error, run.finished_at = Run.Status.FAILED, error.message[:1000], timezone.now()
        run.save()
        log.warning("run could not be planned", code=error.code)
        return []
    if run.trigger and not plan.work:
        # A frequent trigger is cheap: nothing is stale, so nothing is recorded.
        run.delete()
        log.info("trigger had nothing to build", trigger=run.trigger)
        return []
    settled = {"reuse": "reused", "keep": "kept", "inline": "inlined"}
    with transaction.atomic():
        run.plan = plan.model_dump(mode="json")
        run.save()
        run.nodes.all().delete()
        for position, step in enumerate(plan.steps):
            values = step.model_dump(include={"node", "type", "outputs", "action", "reason", "fingerprint", "needs"})
            status = settled[step.action] if step.settled else NodeExecution.Status.QUEUED
            NodeExecution.objects.create(run=run, position=position, status=status, **values)
    working = {step.node for step in plan.work}
    log.info("run planned", steps=len(plan.steps), work=len(working))
    return [
        Step(
            node=step.node,
            needs=[need for need in step.needs if need in working],
            pool=step.pool,
            retries=step.retries,
            timeout=(duration_parse(step.timeout) if step.timeout else timedelta(hours=12)).total_seconds(),
        )
        for step in plan.work
    ]


@contextmanager
def fingerprint_lock(project: Project, node: str, fingerprint: str, beat: Callable[[], None]) -> Generator[None]:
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


def node_execute(*, run_id: str, node: str, beat: Callable[[], None]) -> str:
    """Run one step in a subprocess and record what it left. Returns `good`, `failed` or `waiting`.

    Raises only when the infrastructure failed, so Temporal retries only that.
    """
    execution = NodeExecution.objects.select_related("run__project", "run__created_by").get(run_id=run_id, node=node)
    run, project = execution.run, execution.run.project
    # After an approval the step runs once more: it finds its snapshots, writes what lives outside and publishes.
    resumed = execution.status == NodeExecution.Status.WAITING
    execution.status = NodeExecution.Status.RUNNING
    execution.attempts += 1
    execution.started_at = execution.started_at or timezone.now()
    execution.save()
    log = logger.bind(run=run_id, project=project.slug, node=node, attempt=execution.attempts)
    store, number = store_open(project.slug), execution.attempts * 1_000_000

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
    with fingerprint_lock(project, node, step.fingerprint, beat):
        there = all(store.manifest_get(dataset, step.fingerprint) for dataset in step.stored)
        if there and (resumed or not plan.forced(node)):
            step.action = "reuse"
        try:
            answer = run_task(run, "node", beat, output, node=node, plan=plan.model_dump(mode="json"))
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
    if resumed and result.status == "reused" and execution.action == "build":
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
        values = {**check.model_dump(), "label": check.label[:500], "detail": check.detail[:500]}
        CheckResult.objects.create(
            project=run.project, environment=run.environment, fingerprint=fingerprint, run=run, **values
        )
    execution.status = result.status
    execution.rows = result.rows
    execution.peak_memory = result.peak_memory
    execution.error = result.error
    execution.finished_at = None if result.status == "waiting" else timezone.now()
    execution.save()
    if result.status == "waiting":
        for dataset in {check.node for check in result.checks if check.status == "waiting"}:
            Approval.objects.update_or_create(
                run=run, node=dataset, defaults={"fingerprint": fingerprint, "status": "waiting"}
            )
            transaction.on_commit(lambda dataset=dataset: notify(run=run, event="approval_waiting", node=dataset))
        return "waiting"
    if result.status not in ("built", "reused") or len(snapshots) < len(stored):
        return "failed"
    approval = run.approvals.filter(node__in=execution.outputs, status="approved").first()
    actor = (approval and approval.decided_by) or run.created_by
    for snapshot in snapshots:
        pointer_move(project=run.project, environment=run.environment, snapshot=snapshot, actor=actor)
    return "good"


def snapshots_record(*, run: Run, datasets: list[str], fingerprint: str) -> list[Snapshot]:
    """The snapshots that a step left in the store, as rows that lists can read."""
    store, found = store_open(run.project.slug), []
    for dataset in datasets:
        manifest = store.manifest_get(dataset, fingerprint)
        if manifest is None:
            continue
        values = {
            "kind": manifest.kind,
            "rows": manifest.rows,
            "size": manifest.output.size if manifest.output else 0,
            "built_at": manifest.created_at,
            "manifest": manifest.model_dump(mode="json"),
        }
        snapshot, _ = Snapshot.objects.update_or_create(
            project=run.project,
            node=dataset,
            fingerprint=fingerprint,
            defaults=values,
            create_defaults={**values, "commit": run.commit, "environment": run.environment, "run": run},
        )
        found.append(snapshot)
    return found


def node_fail(*, run_id: str, node: str, error: str) -> None:
    """The infrastructure failed more often than the step may be retried."""
    NodeExecution.objects.filter(run_id=run_id, node=node).update(
        status="failed", error=error, finished_at=timezone.now()
    )
    logger.error("step failed after its last attempt", run=run_id, node=node, error=error)


def run_finish(*, run_id: str, cancelled: bool) -> str:
    run = Run.objects.select_related("project", "created_by").filter(id=run_id).first()
    if run is None:
        return "nothing"
    if run.finished_at:
        return run.status
    with transaction.atomic():
        left = run.nodes.filter(status__in=["queued", "running", "waiting"])
        reason = "the run was cancelled" if cancelled else "upstream failed"
        left.update(status="skipped", error=reason, finished_at=timezone.now())
        run.approvals.filter(status="waiting").update(status="expired")
        # A step that was current is skipped as well when something it reads has failed now.
        broken: set[str] = set()
        for execution in run.nodes.order_by("position"):
            if execution.status == "reused" and broken & set(execution.needs):
                execution.status, execution.error = "skipped", "upstream failed"
                execution.save()
            if execution.status in ("failed", "skipped"):
                broken.add(execution.node)
        run.status = "cancelled" if cancelled else "failed" if broken or run.error else "succeeded"
        run.finished_at = timezone.now()
        run.save()
    logger.info(
        "run finished",
        run=run_id,
        project=run.project.slug,
        environment=run.environment,
        status=run.status,
        duration=round(run.duration or 0, 2),
    )
    if run.status == "succeeded":
        notify(run=run, event="run_succeeded")
    elif run.status == "failed":
        checks = run.nodes.filter(status="failed", error__startswith="checks failed").exists()
        notify(run=run, event="check_failed" if checks else "run_failed")
    return run.status
