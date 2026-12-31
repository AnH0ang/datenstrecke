"""The life of a run: it is asked for, planned and finished."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.durations import duration_parse
from datenstrecke.core.exceptions import ApplicationError, DefinitionError
from datenstrecke.integrations import temporal
from datenstrecke.integrations.posthog import usage_record
from datenstrecke.integrations.runtime import runtime_run
from datenstrecke.organizations.models import UsageRecord
from datenstrecke.organizations.services.limits import limit_compute_check, limit_storage_check
from datenstrecke.organizations.services.usage import usage_timed
from datenstrecke.projects import repositories
from datenstrecke.projects.models import PROD, Project
from datenstrecke.projects.selectors.projects import definition_get, environment_commit
from datenstrecke.reports.services.sending import reports_dispatch
from datenstrecke.runs.models import Approval, NodeExecution, Run
from datenstrecke.runs.plan import Plan, targets_resolve
from datenstrecke.runs.selectors.payloads import payload_get, tenancy_get
from datenstrecke.runs.services.notifications import run_end_notify, run_recover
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
    limit_compute_check(organization=project.organization)
    limit_storage_check(organization=project.organization)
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
        token_maker=actor.token_maker,
    )
    run.full_clean()
    run.save()
    if not trigger:
        transaction.on_commit(lambda: run_start(run=run))
    return run


def run_start(*, run: Run) -> None:
    """The run of a trigger starts inside a workflow of the trigger, which knows what comes after it."""
    try:
        if run.trigger:
            asked = ("trigger", run.project.slug, run.trigger, str(run.id))
            temporal.workflow_start(*asked, id=f"trigger:{run.id}", fair=run.project.space)
        else:
            temporal.workflow_start("build", str(run.id), id=str(run.id), fair=run.project.space)
    except ApplicationError as error:
        Run.objects.filter(id=run.id).update(status=Run.Status.FAILED, error=error.message, finished_at=timezone.now())
        logger.error("run could not be started", run=str(run.id), project=run.project.slug, error=error.message)
        raise
    logger.info("run started", run=str(run.id), project=run.project.slug, environment=run.environment)


def run_cancel(*, run: Run) -> Run:
    if run.status not in Run.ACTIVE:
        raise ApplicationError(_("The run has already ended"), code="run_ended")
    temporal.workflow_cancel(str(run.id))
    return run


def run_task(
    *, run: Run, task: str, beat: Callable[[], None], output: Callable[[str], None] = lambda text: None, **values: Any
) -> dict[str, Any]:
    """Run one task of the engine with the files, the parameters and the connections of a run."""
    payload, secrets = payload_get(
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
    checkout = repositories.checkout(run.project.folder, run.commit)
    kind = UsageRecord.Kind.STEP if task == "node" else UsageRecord.Kind.TASK
    with usage_timed(project=run.project, kind=kind, detail=values.get("node", task)):
        return runtime_run(
            checkout=checkout,
            payload=payload,
            secrets=secrets,
            tenancy=tenancy_get(project=run.project),
            beat=beat,
            output=output,
        )


def run_plan(*, run_id: str, beat: Callable[[], None]) -> list[Step]:
    """Compute and store the plan. Returns the steps that have something to do."""
    run = Run.objects.select_related("project", "created_by").get(id=run_id)
    data = {"status": Run.Status.RUNNING, "started_at": run.started_at or timezone.now()}
    model_update(instance=run, fields=[*data], data=data)
    log = logger.bind(run=run_id, project=run.project.slug, environment=run.environment)
    try:
        plan = Plan.model_validate(run_task(run=run, task="plan", beat=beat))
    except ApplicationError as error:
        # `run_finish` ends a run with an error as failed, and tells who wants to know.
        model_update(instance=run, fields=["error"], data={"error": error.message[:1000]})
        log.warning("run could not be planned", code=error.code)
        return []
    if run.trigger and not plan.work:
        # A frequent trigger is cheap: nothing is stale, so nothing is recorded.
        run_recover(run=run, kept=False)
        run.delete()
        log.info("trigger had nothing to build", trigger=run.trigger)
        return []
    status = NodeExecution.Status
    settled = {"reuse": status.REUSED, "keep": status.KEPT, "inline": status.INLINED}
    with transaction.atomic():
        model_update(instance=run, fields=["plan"], data={"plan": plan.model_dump(mode="json")})
        run.nodes.all().delete()
        for position, step in enumerate(plan.steps):
            values = step.model_dump(include={"node", "type", "outputs", "action", "reason", "fingerprint", "needs"})
            state = settled[step.action] if step.settled else status.QUEUED
            execution = NodeExecution(run=run, position=position, status=state, **values)
            execution.full_clean()
            execution.save()
    working = {step.node for step in plan.work}
    pools = run.project.organization.pools
    if closed := sorted({step.pool for step in plan.work} - {temporal.DEFAULT, *pools}) if pools else []:
        reason = f"The organization may not use the pool {closed[0]}. It has {', '.join([temporal.DEFAULT, *pools])}"
        model_update(instance=run, fields=["error"], data={"error": reason})
        log.warning("run names a pool that is closed to it", pool=closed[0])
        return []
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


def run_fail(*, run_id: str, error: str) -> None:
    """The infrastructure failed more often than the planning may be retried. `run_finish` then ends the run."""
    Run.objects.filter(id=run_id).update(error=error[:1000])
    logger.error("run could not be planned after the last attempt", run=run_id, error=error)


def run_finish(*, run_id: str, cancelled: bool) -> str:
    run = Run.objects.select_related("project", "created_by").filter(id=run_id).first()
    if run is None:
        return "nothing"
    if run.finished_at:
        return run.status
    status = NodeExecution.Status
    with transaction.atomic():
        left = run.nodes.filter(status__in=[status.QUEUED, status.RUNNING, status.WAITING])
        reason = "the run was cancelled" if cancelled else "upstream failed"
        left.update(status=status.SKIPPED, error=reason, finished_at=timezone.now())
        run.approvals.filter(status=Approval.Status.WAITING).update(status=Approval.Status.EXPIRED)
        # A step that was current is skipped as well when something it reads has failed now.
        broken: set[str] = set()
        for execution in run.nodes.order_by("position"):
            if execution.status == status.REUSED and broken & set(execution.needs):
                data = {"status": status.SKIPPED, "error": "upstream failed"}
                model_update(instance=execution, fields=[*data], data=data)
            if execution.status in (status.FAILED, status.SKIPPED):
                broken.add(execution.node)
        ended = Run.Status.FAILED if broken or run.error else Run.Status.SUCCEEDED
        data = {"status": Run.Status.CANCELLED if cancelled else ended, "finished_at": timezone.now()}
        model_update(instance=run, fields=[*data], data=data)
    logger.info(
        "run finished",
        run=run_id,
        project=run.project.slug,
        environment=run.environment,
        status=run.status,
        duration=round(run.duration or 0, 2),
    )
    usage_record(
        user=run.created_by,
        event="run_finish",
        status=run.status,
        # Branches can have the name of a person.
        environment=PROD if run.environment == PROD else "dev",
        duration=round(run.duration or 0, 2),
        steps=run.nodes.count(),
        models_trained=run.nodes.filter(status=status.BUILT, type__startswith="train").count(),
    )
    run_end_notify(run=run)
    reports_dispatch(run=run)
    return run.status
