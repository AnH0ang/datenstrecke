"""Triggers are written in the manifest on `main`. Temporal keeps their schedules."""

from datetime import datetime
from zoneinfo import ZoneInfo

import structlog
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import Run, TriggerState
from datenstrecke.runs.selectors.triggers import schedule_id, triggers_get
from datenstrecke.runs.services.runs import run_create
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def trigger_sync(*, project: Project) -> None:
    """Write the triggers on `main` to Temporal Schedules."""
    triggers = triggers_get(project=project)
    paused = set(project.trigger_states.filter(paused=True).values_list("name", flat=True))
    for name, trigger in triggers.items():
        temporal.schedule_set(
            schedule_id(project=project, name=name),
            workflow="trigger",
            args=[project.slug, name],
            cron=trigger.cron,
            timezone=trigger.timezone,
            paused=name in paused,
        )
    for known in temporal.schedule_list(schedule_id(project=project)):
        if known.removeprefix(schedule_id(project=project)) not in triggers:
            temporal.schedule_delete(known)


def trigger_pause(*, project: Project, name: str, paused: bool) -> TriggerState:
    if name not in triggers_get(project=project):
        raise ApplicationError(f"No trigger {name} on main", code="unknown_trigger")
    known = TriggerState.objects.filter(project=project, name=name).first()
    state = known or TriggerState(project=project, name=name)
    state.paused = paused
    state.full_clean()
    state.save()
    trigger_sync(project=project)
    return state


def trigger_run(*, project: Project, name: str, actor: User, scheduled_at: datetime | None = None) -> Run:
    """Create the run of a trigger: for its schedule, or now because a person asked."""
    trigger = triggers_get(project=project).get(name)
    if trigger is None:
        raise ApplicationError(f"No trigger {name} on main", code="unknown_trigger")
    return run_create(
        project=project,
        environment=PROD,
        actor=actor,
        targets=trigger.build,
        params={key: str(value) for key, value in trigger.params.items()},
        run_date=(scheduled_at or timezone.now()).astimezone(ZoneInfo(trigger.timezone)).date(),
        trigger=name if scheduled_at else "",
    )


def trigger_fire(*, slug: str, name: str, scheduled_at: datetime) -> str | None:
    """What a schedule does. The run belongs to the trigger account, never to who wrote the trigger."""
    project = Project.objects.filter(slug=slug).first()
    if project is None:
        logger.warning("trigger of a deleted project fired", project=slug, trigger=name)
        return None
    account = User.objects.get(project=project, username=f"{slug}+trigger")
    run = trigger_run(project=project, name=name, actor=account, scheduled_at=scheduled_at)
    logger.info("trigger fired", run=str(run.id), project=slug, trigger=name)
    return str(run.id)
