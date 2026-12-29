"""What goes wrong in `prod` without an event of its own: a run that goes on for too long, a trigger that never fired,
a dataset that nobody has built for too long.

A schedule asks every few minutes. It runs on the interactive pool, so that it also works when no worker of the default
pool is left.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import structlog
from django.utils import timezone

from datenstrecke.common.services import model_update
from datenstrecke.flows.flow import Manifest
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import definition_get, manifest_get
from datenstrecke.runs.models import NodeExecution, Run, TriggerState
from datenstrecke.runs.notify import Notify
from datenstrecke.runs.selectors.lateness import run_overlaps, run_times
from datenstrecke.runs.selectors.nodes import NodeState, node_state_list
from datenstrecke.runs.selectors.triggers import schedule_id
from datenstrecke.runs.services.alerts import alert_close, alert_open
from datenstrecke.runs.services.notifications import dataset_age_notify, run_notify, trigger_missed_notify

logger = structlog.get_logger(__name__)

GRACE = timedelta(minutes=10)


def lateness_schedule() -> None:
    temporal.schedule_set("lateness", workflow="lateness", args=[], cron="*/5 * * * *", pool=temporal.INTERACTIVE)


def lateness_check(*, now: datetime | None = None) -> None:
    """Look at every project with a rule that asks for one of these events."""
    now = now or timezone.now()
    schedules: dict[str, datetime | None] | None = None
    for project in Project.objects.filter(channels__isnull=False).distinct():
        try:
            manifest = manifest_get(project=project, ref=MAIN)
            wanted = {event for rule in (manifest.notify if manifest else []) for event in rule.when}
            if "run_slow" in wanted:
                runs_slow_check(project=project, now=now)
            if manifest and "trigger_missed" in wanted:
                schedules = temporal.schedule_list("trigger:") if schedules is None else schedules
                triggers_missed_check(project=project, manifest=manifest, schedules=schedules, now=now)
            if manifest and "dataset_outdated" in wanted:
                datasets_outdated_check(project=project, rules=manifest.notify, now=now)
        except Exception:
            # Whatever is wrong with one project, the others still want to know.
            logger.exception("lateness was not checked", project=project.slug)


def runs_slow_check(*, project: Project, now: datetime) -> None:
    """A run is slow when it took more than twice as long as its steps usually do, and ten minutes more."""
    for run in project.runs.filter(environment=PROD, status=Run.Status.RUNNING).select_related("project", "created_by"):
        taken, usual = run_times(run=run, now=now)
        if usual is None or taken <= max(2 * usual, usual + GRACE):
            continue
        going = run.nodes.filter(status=NodeExecution.Status.RUNNING).values_list("node", flat=True)
        lines = [f"It has been running for {in_words(taken)}, and usually takes {in_words(usual)}"]
        lines += [f"Running now: {', '.join(going)}"] if going else ["No step is running. Look at the workers"]
        alert = alert_open(project=project, event="run_slow", subject=str(run.id))
        run_notify(run=run, event="run_slow", detail="\n".join(lines), alerts=[alert])


def triggers_missed_check(
    *, project: Project, manifest: Manifest, schedules: dict[str, datetime | None], now: datetime
) -> None:
    """Compare when a trigger should have fired with when it did, and remember the next time."""
    states = {state.name: state for state in project.trigger_states.all()}
    for name, trigger in manifest.triggers.items():
        if not trigger.cron and not trigger.watch:
            continue
        state = states.get(name) or TriggerState.objects.create(project=project, name=name)
        due, following = state.due_at, schedules.get(schedule_id(slug=project.slug, name=name))
        if state.paused:
            following = None
        elif due and (state.fired_at is None or state.fired_at < due):
            if now < due + GRACE:
                continue
            if not run_overlaps(project=project, trigger=name, at=due):
                verb = "looked at its data" if trigger.watch else "started"
                there = due.astimezone(ZoneInfo(trigger.timezone))
                first = f"It should have {verb} at {there:%Y-%m-%d %H:%M} {trigger.timezone}"
                lines = [first, obstacle(project=project, state=state)]
                text = "\n".join(filter(None, lines))
                trigger_missed_notify(project=project, rules=manifest.notify, name=name, text=text)
        model_update(instance=state, fields=["due_at"], data={"due_at": following})


def obstacle(*, project: Project, state: TriggerState) -> str:
    """The most likely reason for a trigger that did not fire."""
    if state.error:
        return state.error
    errors = definition_get(project=project, ref=MAIN).errors
    if errors:
        return f"main has an error. {errors[0].file}:{errors[0].line}: {errors[0].message}"
    if not temporal.pool_workers(temporal.DEFAULT):
        return "No worker of the default pool is online"
    return ""


def datasets_outdated_check(*, project: Project, rules: list[Notify], now: datetime) -> None:
    """Compare the age of what `prod` holds with what the datasets promise. Told once, and once when it is over."""
    promised = {state.node: state for state in node_state_list(project=project, environment=PROD, now=now)}
    promised = {name: state for name, state in promised.items() if state.max_age and state.built_at}
    outdated = [state for state in promised.values() if state.outdated]
    for state in outdated:
        alert = alert_open(project=project, event="dataset_outdated", subject=state.node)
        text = "\n".join(filter(None, [age_in_words(state=state, now=now), hindrance(state=state)]))
        dataset_age_notify(
            project=project, rules=rules, event="dataset_outdated", state=state, text=text, alerts=[alert]
        )
    over = project.alerts.filter(event="dataset_outdated").exclude(subject__in=[state.node for state in outdated])
    for name in [*over.values_list("subject", flat=True)]:
        # Without a promise, there is nothing to say about its age any more.
        if alert_close(project=project, events=["dataset_outdated"], subject=name) and (state := promised.get(name)):
            text = age_in_words(state=state, now=now)
            dataset_age_notify(project=project, rules=rules, event="dataset_fresh", state=state, text=text)


def age_in_words(*, state: NodeState, now: datetime) -> str:
    assert state.built_at
    built, whose = (
        state.built_at.astimezone(UTC),
        "Its snapshot" if state.snapshot else f"The snapshot of {state.dataset}",
    )
    age = in_words(now - built)
    return f"{whose} is from {built:%Y-%m-%d %H:%M} UTC, {age} ago. It may get {state.max_age} old"


def hindrance(*, state: NodeState) -> str:
    """What the last build of an outdated dataset says about the reason."""
    if state.last is None or state.snapshot is None or state.last.created_at < state.snapshot.built_at:
        return ""
    if state.last.status == NodeExecution.Status.WAITING:
        return "A newer snapshot waits for an approval"
    return f"Its last build failed: {state.last.error}" if state.last.status == NodeExecution.Status.FAILED else ""


def in_words(duration: timedelta) -> str:
    hours, minutes = divmod(round(duration.total_seconds() / 60), 60)
    if hours >= 48:
        return f"{hours // 24} d {hours % 24} h"
    return f"{hours} h {minutes} min" if hours else f"{minutes} min" if minutes else "less than a minute"
