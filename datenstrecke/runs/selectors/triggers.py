from dataclasses import dataclass
from datetime import datetime
from typing import Any

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.flow import Trigger
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.models import Run


def schedule_id(*, project: Project, name: str = "") -> str:
    """How the schedule of a trigger is called in Temporal. Without a name, the prefix of all of them."""
    return f"trigger:{project.slug}:{name}"


def triggers_get(*, project: Project) -> dict[str, Trigger]:
    """The triggers in the manifest on `main`."""
    manifest = definition_get(project=project, ref=MAIN).manifest
    return manifest.triggers if manifest else {}


@dataclass(frozen=True)
class TriggerView:
    name: str
    cron: str
    timezone: str
    build: list[str]
    params: dict[str, Any]
    paused: bool
    next_run_at: datetime | None
    last_run: Run | None


def trigger_list(*, project: Project) -> tuple[list[TriggerView], bool]:
    """Triggers on `main`, and whether their schedules could be read."""
    triggers = triggers_get(project=project)
    if not triggers:
        return [], True
    paused = set(project.trigger_states.filter(paused=True).values_list("name", flat=True))
    try:
        following, online = temporal.schedule_list(schedule_id(project=project)), True
    except ApplicationError:
        following, online = {}, False
    runs = Run.objects.filter(project=project, environment=PROD).defer("plan").order_by("-created_at")
    views = []
    for name, trigger in triggers.items():
        views.append(
            TriggerView(
                name=name,
                cron=trigger.cron,
                timezone=trigger.timezone,
                build=list(trigger.build),
                params={key: str(value) for key, value in trigger.params.items()},
                paused=name in paused,
                next_run_at=None if name in paused else following.get(schedule_id(project=project, name=name)),
                last_run=runs.filter(trigger=name).first(),
            )
        )
    return views, online
