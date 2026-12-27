import hashlib
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import structlog
from django.conf import settings
from django.db import connection as database
from django.db import transaction
from django.utils import timezone

from datenstrecke.access.services import audit_record
from datenstrecke.connections.selectors import connection_resolve
from datenstrecke.connections.services import channel_send
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.checks import CheckResult as EngineCheck
from datenstrecke.engine.durations import duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.executor import StepResult
from datenstrecke.engine.flow import Manifest as ProjectManifest
from datenstrecke.engine.plan import Plan, targets_resolve
from datenstrecke.engine.store import Manifest
from datenstrecke.integrations import temporal
from datenstrecke.integrations.mlflow import model_alias_set
from datenstrecke.integrations.runtime import InfrastructureError, environment_ensure, runtime_run
from datenstrecke.integrations.store import log_write, store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project, environment_of
from datenstrecke.projects.selectors import definition_get, environment_commit
from datenstrecke.projects.services import branch_merge, remote_push
from datenstrecke.runs.models import (
    Approval,
    CheckResult,
    NodeExecution,
    Pointer,
    Pool,
    Run,
    Snapshot,
    TriggerState,
)
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)

RETENTION = "retention"
SETTLED = {"reuse": "reused", "keep": "kept", "inline": "inlined"}


@dataclass(frozen=True)
class Step:
    """What the workflow knows about a step: names and times, never data."""

    node: str
    needs: list[str]
    pool: str
    retries: int
    timeout: float


# ------------------------------------------------------------------ starting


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
    wrong = [item for item in definition.diagnostics if item.severity == "error"]
    if wrong:
        raise ApplicationError(f"{wrong[0].file}:{wrong[0].line}: {wrong[0].message}", code="invalid_definition")
    chosen = list(targets or [])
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


def payload_build(
    *, project: Project, environment: str, commit: str, **values: Any
) -> tuple[dict[str, Any], dict[str, str]]:
    """The payload of a runtime task and the secrets that go beside it."""
    bindings, secrets = connection_resolve(project=project, environment=environment)
    payload = {
        "project": project.slug,
        "store": settings.DATENSTRECKE_STORE,
        "environment": environment,
        "connections": bindings,
        "current": pointers_get(project=project, environment=environment),
        "tracking_uri": settings.MLFLOW_TRACKING_URI,
        "workspace": project.slug,
        "commit": commit,
        "run_date": timezone.localdate().isoformat(),
        **values,
    }
    return payload, secrets


def run_payload(run: Run, **values: Any) -> tuple[dict[str, Any], dict[str, str]]:
    return payload_build(
        project=run.project,
        environment=run.environment,
        commit=run.commit,
        run_date=run.run_date.isoformat(),
        params=run.params,
        targets=run.targets,
        force=run.force,
        **values,
    )


# ------------------------------------------------------------------ the three activities


def run_plan(*, run_id: str, beat: Callable[[], None]) -> list[Step]:
    """Compute and store the plan. Returns the steps that have something to do."""
    run = Run.objects.select_related("project").get(id=run_id)
    run.status, run.started_at = Run.Status.RUNNING, run.started_at or timezone.now()
    run.save()
    log = logger.bind(run=run_id, project=run.project.slug, environment=run.environment)
    payload, secrets = run_payload(run, task="plan")
    checkout = repositories.checkout(run.project.slug, run.commit)
    try:
        plan = Plan.model_validate(runtime_run(checkout=checkout, payload=payload, secrets=secrets, beat=beat))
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
    with transaction.atomic():
        run.plan = plan.model_dump(mode="json")
        run.save()
        run.nodes.all().delete()
        for position, step in enumerate(plan.steps):
            NodeExecution.objects.create(
                run=run,
                node=step.node,
                type=step.type,
                outputs=step.outputs,
                position=position,
                action=step.action,
                reason=step.reason,
                fingerprint=step.fingerprint,
                needs=step.needs,
                status=SETTLED[step.action] if step.settled else NodeExecution.Status.QUEUED,
            )
    working = {step.node for step in plan.work}
    log.info("run planned", steps=len(plan.steps), work=len(working))
    return [
        Step(
            node=step.node,
            needs=[need for need in step.needs if need in working],
            pool=step.pool,
            retries=step.retries,
            timeout=duration_parse(step.timeout).total_seconds() if step.timeout else 12 * 3600,
        )
        for step in plan.work
    ]


@contextmanager
def fingerprint_lock(project: Project, node: str, fingerprint: str, beat: Callable[[], None]) -> Iterator[None]:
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
    execution = NodeExecution.objects.select_related("run__project").get(run_id=run_id, node=node)
    run, project = execution.run, execution.run.project
    # After an approval the step runs once more: it finds its snapshots, writes what lives outside and publishes.
    resumed = execution.status == NodeExecution.Status.WAITING
    execution.status = NodeExecution.Status.RUNNING
    execution.attempts += 1
    execution.started_at = execution.started_at or timezone.now()
    execution.save()
    plan = Plan.model_validate(run.plan)
    store = store_open(project.slug)
    number = execution.attempts * 1_000_000
    log = logger.bind(run=run_id, project=project.slug, node=node, attempt=execution.attempts)

    def output(text: str) -> None:
        nonlocal number
        number += 1
        log_write(store, str(run.id), node, number, text)

    if resumed:
        output("Approved\n")
    elif execution.attempts > 1:
        output(f"Attempt {execution.attempts}\n")
    with fingerprint_lock(project, node, execution.fingerprint, beat):
        step = plan.step(node)
        forced = plan.force and node in plan.targets and not resumed
        there = all(store.manifest_get(data, step.fingerprint) for data in step.stored)
        if step.action == "build" and not forced and there:
            step.action = "reuse"
        payload, secrets = run_payload(run, task="node", node=node, plan=plan.model_dump(mode="json"))
        checkout = repositories.checkout(project.slug, run.commit)
        try:
            answer = runtime_run(checkout=checkout, payload=payload, secrets=secrets, beat=beat, output=output)
            result = StepResult.model_validate(answer)
        except ApplicationError as error:
            result = StepResult(node=node, status="failed", error=error.message)
        except InfrastructureError as error:
            output(f"{error}\n")
            log.warning("step attempt failed", error=str(error))
            raise
    if result.retryable:
        output(f"{result.error}\n")
        log.warning("step attempt failed", error=result.error)
        raise InfrastructureError(result.error)
    if result.error:
        output(f"{result.error}\n")
    if resumed and result.status == "reused" and execution.action == "build":
        result.status = "built"
    outcome = node_record(execution=execution, result=result, stored=step.stored)
    # An error of project code can quote data, so its text stays in the log of the run.
    log.info("step finished", status=result.status, rows=result.rows, duration=round(result.duration, 2))
    return outcome


@transaction.atomic
def node_record(*, execution: NodeExecution, result: StepResult, stored: list[str]) -> str:
    """Record the snapshots and check results of a step, and move the pointers of its data nodes together."""
    run = execution.run
    store = store_open(run.project.slug)
    manifests = [store.manifest_get(data, execution.fingerprint) for data in stored]
    snapshots = [snapshot_record(run=run, manifest=manifest) for manifest in manifests if manifest]
    CheckResult.objects.filter(run=run, node__in=execution.outputs).delete()
    for check in result.checks:
        CheckResult.objects.create(
            project=run.project,
            environment=run.environment,
            fingerprint=execution.fingerprint,
            run=run,
            **{**check.model_dump(), "label": check.label[:500], "detail": check.detail[:500]},
        )
    execution.status = result.status
    execution.rows = result.rows
    execution.peak_memory = result.peak_memory
    execution.error = result.error
    execution.finished_at = None if result.status == "waiting" else timezone.now()
    execution.save()
    if result.status == "waiting":
        for data in dict.fromkeys(check.node for check in result.checks if check.status == "waiting"):
            Approval.objects.update_or_create(
                run=run, node=data, defaults={"fingerprint": execution.fingerprint, "status": "waiting"}
            )
            transaction.on_commit(lambda data=data: notify(run=run, event="approval_waiting", node=data))
        return "waiting"
    if result.status in ("built", "reused") and len(snapshots) == len(stored):
        approver = run.approvals.filter(node__in=execution.outputs, status="approved").select_related("decided_by")
        actor = next((approval.decided_by for approval in approver if approval.decided_by), run.created_by)
        for snapshot in snapshots:
            pointer_move(project=run.project, environment=run.environment, snapshot=snapshot, actor=actor)
        return "good"
    return "failed"


def snapshot_record(*, run: Run, manifest: Manifest) -> Snapshot:
    values = {
        "kind": manifest.kind,
        "rows": manifest.rows,
        "size": manifest.output.size if manifest.output else 0,
        "built_at": manifest.created_at,
        "manifest": manifest.model_dump(mode="json"),
    }
    snapshot, _ = Snapshot.objects.update_or_create(
        project=run.project,
        node=manifest.node,
        fingerprint=manifest.fingerprint,
        defaults=values,
        create_defaults={**values, "commit": run.commit, "environment": run.environment, "run": run},
    )
    return snapshot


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
        broken_skip(run)
        failed = run.nodes.filter(status__in=["failed", "skipped"]).exists() or bool(run.error)
        run.status = "cancelled" if cancelled else "failed" if failed else "succeeded"
        run.finished_at = ended = timezone.now()
        run.save()
    logger.info(
        "run finished",
        run=run_id,
        project=run.project.slug,
        environment=run.environment,
        status=run.status,
        duration=round((ended - (run.started_at or ended)).total_seconds(), 2),
    )
    if run.status == "failed":
        broken = run.nodes.filter(status="failed", error__startswith="checks failed").exists()
        notify(run=run, event="check_failed" if broken else "run_failed")
    elif run.status == "succeeded":
        notify(run=run, event="run_succeeded")
    return run.status


def broken_skip(run: Run) -> None:
    """A step that was current is skipped as well when something it reads has failed now."""
    broken: set[str] = set()
    for execution in run.nodes.order_by("position"):
        if execution.status == "reused" and broken & set(execution.needs):
            execution.status, execution.error = "skipped", "upstream failed"
            execution.save()
        if execution.status in ("failed", "skipped"):
            broken.add(execution.node)


# ------------------------------------------------------------------ cancel and approve


def run_cancel(*, run: Run) -> Run:
    if not run.active:
        raise ApplicationError("The run has already ended", code="run_ended")
    temporal.workflow_cancel(str(run.id))
    return run


def approval_decide(*, run: Run, node: str, approve: bool, comment: str, actor: User) -> Approval:
    """Record what a person decided about the new snapshot of a data node, and tell the run."""
    with transaction.atomic():
        approval = Approval.objects.select_for_update().filter(run=run, node=node, status="waiting").first()
        if approval is None:
            raise ApplicationError(f"{node} does not wait for an approval", code="not_waiting")
        approval.status = Approval.Status.APPROVED if approve else Approval.Status.REJECTED
        approval.comment, approval.decided_by, approval.decided_at = comment, actor, timezone.now()
        approval.save()
    # The workflow reads the decision from the database, so it is told only after the commit.
    step = run.nodes.filter(outputs__contains=[node]).values_list("node", flat=True).first() or node
    try:
        temporal.workflow_signal(str(run.id), "decide", step)
    except ApplicationError:
        approval.status = Approval.Status.EXPIRED
        approval.save()
        raise
    return approval


@transaction.atomic
def approval_apply(*, run_id: str, node: str) -> str:
    """Take the decisions about the data nodes of a step. Returns `approved`, `failed` or `waiting`.

    An approved step runs once more, which publishes its snapshots. A rejected one fails.
    """
    execution = NodeExecution.objects.select_related("run__project", "run__created_by").get(run_id=run_id, node=node)
    run = execution.run
    approvals = list(run.approvals.select_related("decided_by").filter(node__in=execution.outputs))
    if any(approval.status == Approval.Status.WAITING for approval in approvals):
        return "waiting"
    store = store_open(run.project.slug)
    rejected = [approval for approval in approvals if approval.status != Approval.Status.APPROVED]
    for approval in approvals:
        approved = approval.status == Approval.Status.APPROVED
        who = approval.decided_by.label if approval.decided_by else "someone"
        detail = f"{'approved' if approved else 'rejected'} by {who}"
        results = []
        for check in run.check_results.filter(node=approval.node, type="approval", status="waiting"):
            check.status, check.detail = ("passed" if approved else "failed"), detail
            check.save()
            fields = ("node", "key", "index", "type", "label", "severity", "status", "detail")
            results.append(EngineCheck(**{name: getattr(check, name) for name in fields}))
        if approved:
            # The decision stays with the snapshot, so nobody is asked twice.
            store.checks_put(approval.node, execution.fingerprint, results)
    logger.info("approval applied", run=run_id, project=run.project.slug, node=node, approved=not rejected)
    if not rejected:
        return "approved"
    first = rejected[0]
    who = first.decided_by.label if first.decided_by else "someone"
    execution.status = "failed"
    execution.error = f"{first.node} rejected by {who}{f': {first.comment}' if first.comment else ''}"
    execution.finished_at = timezone.now()
    execution.save()
    return "failed"


# ------------------------------------------------------------------ pointers


def pointers_get(*, project: Project, environment: str) -> dict[str, str]:
    return dict(Pointer.objects.filter(project=project, environment=environment).values_list("node", "fingerprint"))


@transaction.atomic
def pointer_move(*, project: Project, environment: str, snapshot: Snapshot, actor: User | None) -> Pointer:
    """Make a snapshot the current one of its data node."""
    before = Pointer.objects.filter(project=project, environment=environment, node=snapshot.node).first()
    if before and before.fingerprint == snapshot.fingerprint and before.snapshot_id == snapshot.id:
        return before
    pointer, _ = Pointer.objects.update_or_create(
        project=project,
        environment=environment,
        node=snapshot.node,
        defaults={"fingerprint": snapshot.fingerprint, "snapshot": snapshot, "moved_by": actor},
    )
    if actor:
        audit_record(
            actor=actor,
            operation="pointer_move",
            project=project.slug,
            environment=environment,
            target=f"{snapshot.node}@{snapshot.fingerprint}",
        )
    if snapshot.kind == "model":
        version = snapshot.manifest["model"]["version"]
        transaction.on_commit(
            lambda: model_alias_set(project=project.slug, node=snapshot.node, environment=environment, version=version)
        )
    return pointer


def pointers_copy(*, project: Project, source: str, target: str) -> None:
    """A new environment starts with what its origin points at. No data is copied."""
    for pointer in Pointer.objects.filter(project=project, environment=environment_of(source)):
        Pointer.objects.update_or_create(
            project=project,
            environment=target,
            node=pointer.node,
            defaults={"fingerprint": pointer.fingerprint, "snapshot": pointer.snapshot},
        )


# ------------------------------------------------------------------ publish and triggers


def branch_publish(*, project: Project, branch: str, build: bool, actor: User) -> tuple[str, Run | None]:
    """Check a branch as `prod` would see it, merge it, and bring schedules and `prod` up to date."""
    from datenstrecke.flows.services import task_run

    current = next((item for item in repositories.branch_list(project.slug) if item.name == branch), None)
    if current is None or branch == MAIN:
        raise ApplicationError(f"No branch {branch}", code="unknown_ref")
    if current.behind:
        raise ApplicationError("main has newer commits. Update the branch first", code="behind_main")
    if not current.ahead:
        raise ApplicationError("The branch changes nothing", code="nothing_to_do")
    answer = task_run(project=project, environment=PROD, commit=current.commit.id, task="inspect")
    wrong = [item for item in answer["diagnostics"] if item["severity"] == "error"]
    if wrong:
        rest = [{"code": item["code"], "detail": item["message"], "attr": item["node"]} for item in wrong[1:20]]
        message = f"{wrong[0]['file']}:{wrong[0]['line']}: {wrong[0]['message']}"
        raise ApplicationError(f"The check in prod failed. {message}", code="check_failed", extra=rest)
    commit = branch_merge(project=project, branch=branch, actor=actor)
    logger.info("branch published", project=project.slug, branch=branch, commit=commit)
    trigger_sync(project=project)
    remote_push(project=project)
    run = run_create(project=project, environment=PROD, actor=actor) if build else None
    return commit, run


def schedule_id(project: Project, name: str = "") -> str:
    return f"trigger:{project.slug}:{name}"


def trigger_sync(*, project: Project) -> None:
    """Write the triggers on `main` to Temporal Schedules."""
    manifest = definition_get(project=project, ref=MAIN).manifest
    triggers = manifest.triggers if manifest else {}
    paused = set(project.trigger_states.filter(paused=True).values_list("name", flat=True))
    for name, trigger in triggers.items():
        temporal.schedule_set(
            schedule_id(project, name),
            workflow="trigger",
            args=[project.slug, name],
            cron=trigger.cron,
            timezone=trigger.timezone,
            paused=name in paused,
        )
    for known in temporal.schedule_list(schedule_id(project)):
        if known.removeprefix(schedule_id(project)) not in triggers:
            temporal.schedule_delete(known)


def trigger_find(*, project: Project, name: str) -> tuple[ProjectManifest, Any]:
    manifest = definition_get(project=project, ref=MAIN).manifest
    if manifest is None or name not in manifest.triggers:
        raise ApplicationError(f"No trigger {name} on main", code="unknown_trigger")
    return manifest, manifest.triggers[name]


def trigger_pause(*, project: Project, name: str, paused: bool) -> TriggerState:
    trigger_find(project=project, name=name)
    state, _ = TriggerState.objects.update_or_create(project=project, name=name, defaults={"paused": paused})
    trigger_sync(project=project)
    return state


def trigger_fire(*, slug: str, name: str, scheduled_at: datetime) -> str | None:
    """Create the run of a trigger. It belongs to the trigger account, never to who wrote the trigger."""
    project = Project.objects.filter(slug=slug).first()
    if project is None:
        logger.warning("trigger of a deleted project fired", project=slug, trigger=name)
        return None
    _, trigger = trigger_find(project=project, name=name)
    account = User.objects.get(project=project, username=f"{slug}+trigger")
    run = run_create(
        project=project,
        environment=PROD,
        actor=account,
        targets=list(trigger.build),
        params={key: str(value) for key, value in trigger.params.items()},
        run_date=scheduled_at.astimezone(timezone.get_current_timezone()).date(),
        trigger=name,
    )
    logger.info("trigger fired", run=str(run.id), project=slug, trigger=name)
    return str(run.id)


# ------------------------------------------------------------------ notifications


def notify(*, run: Run, event: str, node: str = "") -> None:
    """Send an event of `prod` to the channels that the manifest names."""
    if run.environment != PROD:
        return
    manifest = definition_get(project=run.project, ref=run.commit).manifest
    if manifest is None or manifest.notify is None or event not in manifest.notify.when:
        return
    failed = [f"{item.node}: {item.error}" for item in run.nodes.filter(status="failed")]
    titles = {
        "run_failed": f"{run.project.slug}: a run failed in prod",
        "check_failed": f"{run.project.slug}: a check failed in prod",
        "run_succeeded": f"{run.project.slug}: a run succeeded in prod",
        "approval_waiting": f"{run.project.slug}: {node} waits for an approval",
    }
    starter = f"trigger {run.trigger}" if run.trigger else run.created_by.label
    text = "\n".join([f"Run {run.id}, started by {starter}", *([run.error] if run.error else []), *failed])
    body = {"event": event, "project": run.project.slug, "run": str(run.id), "node": node, "environment": PROD}
    for channel in run.project.channels.filter(name__in=manifest.notify.to):
        channel_send(channel=channel, title=titles[event], text=text, event=body)


# ------------------------------------------------------------------ upkeep


def pools_setup() -> None:
    known = {"default": "Builds", "interactive": "Previews, checks and notebooks"}
    for name, description in known.items():
        Pool.objects.get_or_create(name=name, defaults={"description": description})


@transaction.atomic
def pool_set(*, name: str, description: str) -> Pool:
    pool = Pool.objects.filter(name=name).first() or Pool(name=name)
    pool.description = description
    pool.full_clean()
    pool.save()
    return pool


@transaction.atomic
def pool_delete(*, pool: Pool) -> None:
    if pool.name in ("default", "interactive"):
        raise ApplicationError("Every installation needs this pool", code="built_in_pool")
    pool.delete()


def retention_schedule() -> None:
    temporal.schedule_set(RETENTION, workflow=RETENTION, args=[], cron="17 3 * * *", timezone="UTC", paused=False)


def trained_on(reference: str) -> tuple[str, str]:
    """Data node and fingerprint of `data@fingerprint`."""
    data, _, fingerprint = reference.partition("@")
    return data, fingerprint


def snapshots_collect(*, project: Project, now: datetime | None = None) -> int:
    """Delete snapshots that no pointer, no active run and no retention rule needs."""
    border = (now or timezone.now()) - timedelta(days=project.keep_days)
    kept = set(project.pointers.values_list("snapshot_id", flat=True))
    active = Run.objects.filter(project=project, status__in=Run.ACTIVE)
    working = NodeExecution.objects.filter(run__in=active).values_list("outputs", "fingerprint")
    in_use = {(data, fingerprint) for outputs, fingerprint in working for data in outputs}
    # A model reads its training data again for drift checks.
    models = project.snapshots.filter(id__in=kept, kind="model").values_list("manifest", flat=True)
    trained = {trained_on(manifest["model"]["trained_on"]) for manifest in models}
    store, deleted = store_open(project.slug), 0
    places = project.snapshots.values_list("node", "environment").distinct()
    for node, environment in places:
        rows = project.snapshots.filter(node=node, environment=environment).order_by("-built_at")
        for snapshot in rows[project.keep_snapshots :]:
            key = (snapshot.node, snapshot.fingerprint)
            if snapshot.id in kept or snapshot.built_at > border or key in in_use or key in trained:
                continue
            snapshot.delete()
            store.delete(*key)
            deleted += 1
    if deleted:
        logger.info("snapshots deleted", project=project.slug, deleted=deleted)
    return deleted


def environments_warm() -> None:
    """Install the environment of the templates, so that a new project starts at once."""
    from datenstrecke.engine.templates import template_files

    folder = settings.ENVIRONMENTS_DIR / "templates" / uuid.uuid4().hex[:8]
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("pyproject.toml", "uv.lock"):
        (folder / name).write_text(template_files("empty", "churn", source=str(settings.PACKAGE_DIR))[name])
    try:
        environment_ensure(folder)
        logger.info("template environment is ready")
    except ApplicationError as error:
        logger.warning("template environment was not installed", error=str(error))
