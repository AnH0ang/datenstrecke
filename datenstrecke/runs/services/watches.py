"""Triggers that look at data. A look starts a run only when the data has changed, and has stopped changing."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import structlog
from django.db import transaction

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.trigger import Trigger
from datenstrecke.engine.watching import Look as Seen
from datenstrecke.flows.services import task_execute
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import PROD, Project
from datenstrecke.projects.selectors.projects import environment_commit
from datenstrecke.runs.models import Run, TriggerState
from datenstrecke.runs.selectors.triggers import schedule_id, triggers_get
from datenstrecke.runs.services.triggers import trigger_account_get, trigger_fired, trigger_run

logger = structlog.get_logger(__name__)

NOTHING = "nothing"
"""What was seen when there was no file yet, so that the first one is a change."""


@dataclass(frozen=True)
class Look:
    """What the workflow knows about a look."""

    run: str | None = None
    """The run to walk, because the data has changed."""
    again: bool = False
    """The data looks different, and may still be written. Look again soon."""


def trigger_look(*, slug: str, name: str, now: datetime, beat: Callable[[], None]) -> Look:
    """Compare the data of a trigger with what it was at the last start."""
    project = Project.objects.filter(slug=slug).first()
    trigger = triggers_get(project=project).get(name) if project else None
    if project is None or trigger is None or trigger.watch is None:
        logger.warning("trigger has nothing to look at", project=slug, trigger=name)
        temporal.schedule_delete(schedule_id(slug=slug, name=name))
        return Look()
    # A worker can stop between making a run and saying so.
    left = Run.objects.filter(project=project, environment=PROD, trigger=name, status=Run.Status.QUEUED).first()
    if left:
        return Look(run=str(left.id))
    state = TriggerState.objects.get_or_create(project=project, name=name)[0]
    if state.paused:
        # Between two looks. The schedule itself is paused as well.
        return Look()
    try:
        seen = watch_ask(project=project, name=name, trigger=trigger, now=now, beat=beat)
        look = watch_compare(state=state, trigger=trigger, seen=seen, now=now)
    except ApplicationError as error:
        logger.warning("trigger cannot look", project=slug, trigger=name, error=error.message)
        model_update(instance=state, fields=["error"], data={"error": error.message[:500]})
        return Look()
    trigger_fired(project=project, name=name, scheduled_at=now)
    if look.run:
        logger.info("trigger fired", run=look.run, project=slug, trigger=name)
    return look


def watch_ask(*, project: Project, name: str, trigger: Trigger, now: datetime, beat: Callable[[], None]) -> Seen:
    """What the engine sees."""
    request = {
        "project": project.slug,
        "environment": PROD,
        "commit": environment_commit(project=project, environment=PROD),
        "task": "watch",
        "trigger": name,
        "params": {key: str(value) for key, value in trigger.params.items()},
        "run_date": now.astimezone(ZoneInfo(trigger.timezone)).date().isoformat(),
    }
    answer = task_execute(request=request, beat=beat)
    if answer["error"]:
        raise ApplicationError(answer["error"], code=answer["code"])
    return Seen.model_validate(answer["value"])


@transaction.atomic
def watch_compare(*, state: TriggerState, trigger: Trigger, seen: Seen, now: datetime) -> Look:
    """Decide from two states. What changes is remembered together with the run that it starts."""
    assert trigger.watch
    found = seen.state
    definition = digest(trigger.watch.model_dump_json(exclude={"every"}))
    look, data = Look(), {"error": "", "candidate": ""}
    if state.watched != definition:
        # The first look only finds out how things are.
        data |= {"watched": definition, "seen": found or NOTHING}
    elif found and found != state.seen and not seen.settled and found != state.candidate:
        data["candidate"] = found
        look = Look(again=True)
    elif found and found != state.seen:
        account = trigger_account_get(project=state.project)
        run = trigger_run(project=state.project, name=state.name, actor=account, scheduled_at=now)
        data["seen"] = found
        look = Look(run=str(run.id))
    model_update(instance=state, fields=[*data], data=data)
    return look
