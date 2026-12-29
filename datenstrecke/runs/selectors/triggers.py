from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import manifest_get
from datenstrecke.runs.models import Run, TriggerState, TriggerWebhook
from datenstrecke.runs.trigger import Trigger, Watch


def schedule_id(*, slug: str, name: str = "") -> str:
    """How the schedule of a trigger is called in Temporal. Without a name, the prefix of all of them."""
    return f"trigger:{slug}:{name}"


def triggers_get(*, project: Project) -> dict[str, Trigger]:
    """The triggers in the manifest on `main`."""
    manifest = manifest_get(project=project, ref=MAIN)
    return manifest.triggers if manifest else {}


def trigger_get(*, project: Project, name: str) -> Trigger:
    trigger = triggers_get(project=project).get(name)
    if trigger is None:
        raise ApplicationError(_("No trigger {name} on main"), code="unknown_trigger", values={"name": name})
    return trigger


@dataclass(frozen=True)
class TriggerView:
    name: str
    cron: str
    watch: Watch | None
    after: str
    webhook: bool
    webhook_address: TriggerWebhook | None
    timezone: str
    build: list[str]
    params: dict[str, Any]
    paused: bool
    error: str
    looked_at: datetime | None
    next_run_at: datetime | None
    last_run: Run | None


def trigger_list(*, project: Project) -> tuple[list[TriggerView], bool]:
    """Triggers on `main`, and whether their schedules could be read."""
    triggers = triggers_get(project=project)
    if not triggers:
        return [], True
    states = {state.name: state for state in project.trigger_states.all()}
    webhooks = {webhook.name: webhook for webhook in project.trigger_webhooks.select_related("created_by")}
    try:
        following, online = temporal.schedule_list(schedule_id(slug=project.slug)), True
    except ApplicationError:
        following, online = {}, False
    runs = Run.objects.filter(project=project, environment=PROD).defer("plan").order_by("-created_at")
    views = []
    for name, trigger in triggers.items():
        state = states.get(name) or TriggerState(project=project, name=name)
        views.append(
            TriggerView(
                name=name,
                cron=trigger.cron or "",
                watch=trigger.watch,
                after=trigger.after or "",
                webhook=trigger.webhook,
                webhook_address=webhooks.get(name),
                timezone=trigger.timezone,
                build=list(trigger.build),
                params={key: str(value) for key, value in trigger.params.items()},
                paused=state.paused,
                error=state.error,
                looked_at=state.fired_at if trigger.watch else None,
                next_run_at=None if state.paused else following.get(schedule_id(slug=project.slug, name=name)),
                last_run=runs.filter(trigger=name).first(),
            )
        )
    return views, online
