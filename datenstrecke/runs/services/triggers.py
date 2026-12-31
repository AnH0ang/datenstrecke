"""Triggers are written in the manifest on `main`. Temporal keeps the schedules of those that have one."""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.durations import duration_parse
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import manifest_get
from datenstrecke.runs.models import Run, TriggerState
from datenstrecke.runs.selectors.triggers import schedule_id, trigger_get, triggers_get
from datenstrecke.runs.services.alerts import alert_close
from datenstrecke.runs.services.notifications import trigger_missed_notify
from datenstrecke.runs.services.runs import run_create, run_start
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def trigger_sync(*, project: Project) -> None:
    """Write the triggers on `main` to Temporal Schedules, and forget what belongs to triggers that are gone."""
    triggers = triggers_get(project=project)
    project.trigger_webhooks.exclude(name__in=[name for name, trigger in triggers.items() if trigger.webhook]).delete()
    project.alerts.filter(event="trigger_missed").exclude(subject__in=triggers).delete()
    # The next times can be others now, and what was wrong can be right.
    project.trigger_states.update(due_at=None, error="")
    timed = {name: trigger for name, trigger in triggers.items() if trigger.cron or trigger.watch}
    paused = set(project.trigger_states.filter(paused=True).values_list("name", flat=True))
    for name, trigger in timed.items():
        temporal.schedule_set(
            schedule_id(slug=project.slug, name=name),
            workflow="watch" if trigger.watch else "trigger",
            args=[project.slug, name],
            fair=project.space,
            cron=trigger.cron,
            every=duration_parse(trigger.watch.every) if trigger.watch else None,
            timezone=trigger.timezone,
            paused=name in paused,
        )
    for known in temporal.schedule_list(schedule_id(slug=project.slug)):
        if known.removeprefix(schedule_id(slug=project.slug)) not in timed:
            temporal.schedule_delete(known)


def triggers_hold(*, project: Project) -> list[str]:
    """Pause every trigger of a project that has just been made, and say which ones there are.

    Whoever made it has not asked for any build yet, and the project that it comes from can write to the same places.
    """
    names = [*triggers_get(project=project)]
    for name in names:
        state = TriggerState(project=project, name=name, paused=True)
        state.full_clean()
        state.save()
    return names


def trigger_pause(*, project: Project, name: str, paused: bool) -> TriggerState:
    trigger_get(project=project, name=name)
    known = TriggerState.objects.filter(project=project, name=name).first()
    state = known or TriggerState(project=project, name=name)
    state.paused = paused
    state.full_clean()
    state.save()
    alert_close(project=project, events=["trigger_missed"], subject=name)
    trigger_sync(project=project)
    return state


def trigger_run(
    *,
    project: Project,
    name: str,
    actor: User,
    scheduled_at: datetime | None = None,
    params: dict[str, Any] | None = None,
) -> Run:
    """Create the run of a trigger: for the time at which it fired, or now because a person asked."""
    trigger = trigger_get(project=project, name=name)
    return run_create(
        project=project,
        environment=PROD,
        actor=actor,
        targets=trigger.build,
        params={key: str(value) for key, value in {**trigger.params, **(params or {})}.items()},
        run_date=(scheduled_at or timezone.now()).astimezone(ZoneInfo(trigger.timezone)).date(),
        trigger=name if scheduled_at else "",
    )


def trigger_account_get(*, project: Project) -> User:
    """Whose runs those of the triggers are. They never belong to who wrote the trigger."""
    return User.objects.get(project=project, username=f"{project.slug}+trigger")


def trigger_fire(*, slug: str, name: str, scheduled_at: datetime) -> str | None:
    """What a schedule does. Without a run, the trigger waits for its next time."""
    project = Project.objects.filter(slug=slug).first()
    if project is None:
        logger.warning("trigger of a deleted project fired", project=slug, trigger=name)
        temporal.schedule_delete(schedule_id(slug=slug, name=name))
        return None
    # A worker can stop between making a run and saying so.
    left = Run.Status.QUEUED
    run = project.runs.filter(environment=PROD, trigger=name, status=left, created_at__gte=scheduled_at).first()
    try:
        actor = trigger_account_get(project=project)
        run = run or trigger_run(project=project, name=name, actor=actor, scheduled_at=scheduled_at)
    except ApplicationError as error:
        # Such as an error in the files on `main`. Another attempt would find the same.
        logger.warning("trigger did not fire", project=slug, trigger=name, error=error.message)
        values = {"error": error.message[:500]}
        TriggerState.objects.update_or_create(project=project, name=name, defaults=values)
        return None
    trigger_fired(project=project, name=name, scheduled_at=scheduled_at)
    logger.info("trigger fired", run=str(run.id), project=slug, trigger=name)
    return str(run.id)


def trigger_fired(*, project: Project, name: str, scheduled_at: datetime) -> None:
    """Remember that a trigger did what its schedule wants. If it was missed before, that is over."""
    values = {"fired_at": scheduled_at, "error": ""}
    TriggerState.objects.update_or_create(project=project, name=name, defaults=values)
    alert_close(project=project, events=["trigger_missed"], subject=name)


@transaction.atomic
def trigger_start(*, project: Project, name: str, params: dict[str, Any] | None = None) -> Run:
    """Start a trigger that has no schedule. As with a schedule, one run of it goes on at a time."""
    TriggerState.objects.get_or_create(project=project, name=name)
    # The lock lets one of two calls at once go first.
    state = TriggerState.objects.select_for_update().get(project=project, name=name)
    if state.paused:
        raise ApplicationError(_("The trigger {name} is paused"), code="trigger_paused", values={"name": name})
    if project.runs.filter(environment=PROD, trigger=name, status__in=Run.ACTIVE).exists():
        raise ApplicationError(
            _("A run of the trigger {name} is still going"), code="trigger_busy", values={"name": name}
        )
    now = timezone.now()
    account = trigger_account_get(project=project)
    run = trigger_run(project=project, name=name, actor=account, scheduled_at=now, params=params)
    model_update(instance=state, fields=["fired_at"], data={"fired_at": now})
    transaction.on_commit(lambda: run_start(run=run))
    return run


def trigger_follow(*, run_id: str) -> None:
    """Start the triggers that come after the one whose run has succeeded."""
    run = Run.objects.select_related("project").filter(id=run_id).first()
    if run is None:
        return
    for name, trigger in triggers_get(project=run.project).items():
        if trigger.after != run.trigger:
            continue
        log = logger.bind(project=run.project.slug, trigger=name, after=run.trigger)
        try:
            following = trigger_start(project=run.project, name=name)
        except ApplicationError as error:
            log.warning("trigger did not follow", error=error.message)
            if error.code not in ("trigger_paused", "trigger_busy"):
                manifest = manifest_get(project=run.project, ref=MAIN)
                text = f"It should have started after {run.trigger}\n{error.message}"
                rules = manifest.notify if manifest else []
                trigger_missed_notify(project=run.project, rules=rules, name=name, text=text)
        else:
            alert_close(project=run.project, events=["trigger_missed"], subject=name)
            log.info("trigger follows", run=str(following.id))
