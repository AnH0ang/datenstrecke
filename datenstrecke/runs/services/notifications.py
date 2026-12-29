"""Messages about `prod` to the channels that the rules in the manifest name."""

from django.conf import settings

from datenstrecke.connections.services import channel_send
from datenstrecke.projects.models import PROD, Project
from datenstrecke.projects.selectors.projects import manifest_get
from datenstrecke.runs.models import Alert, CheckResult, NodeExecution, Run, Snapshot
from datenstrecke.runs.notify import Notify
from datenstrecke.runs.selectors.checks import check_list_warned
from datenstrecke.runs.selectors.nodes import NodeState
from datenstrecke.runs.services.alerts import alert_close, alert_open, alert_tell, build_subject

FAILURES = ["run_failed", "check_failed"]

TITLES = {
    "run_failed": "a run failed in prod",
    "run_recovered": "a run succeeds again in prod",
    "run_succeeded": "a run succeeded in prod",
    "run_slow": "a run takes longer than usual in prod",
    "check_failed": "a check failed in prod",
    "check_warned": "a check warns in prod",
    "approval_waiting": "{subject} waits for an approval",
    "trigger_missed": "the trigger {subject} did not run",
    "dataset_outdated": "{subject} is too old in prod",
    "dataset_fresh": "{subject} is fresh again in prod",
}
ENDS = {"dataset_fresh": "dataset_outdated"}
"""The end of a problem that no rule names. Whoever hears of the problem hears of its end as well."""


def event_send(
    *,
    project: Project,
    rules: list[Notify],
    event: str,
    text: str,
    subject: str = "",
    run: str = "",
    node: str = "",
    trigger: str = "",
    page: str = "triggers",
    alerts: list[Alert] | None = None,
) -> None:
    """Send an event to every channel that a rule names for it, but to none that knows of all its `alerts`.

    The message links to the run, or else to a `page` of the project.
    """
    title = f"{project.slug}: {TITLES[event].format(subject=subject)}"
    page = f"runs/{run}?env={PROD}" if run else page
    link = f"{settings.STUDIO_URL}/projects/{project.slug}/{page}" if settings.STUDIO_URL else ""
    body = {
        "event": event,
        "project": project.slug,
        "run": run,
        "node": node,
        "trigger": trigger,
        "environment": PROD,
    }
    names = {name for rule in rules if ENDS.get(event, event) in rule.when for name in rule.to}
    for channel in project.channels.filter(name__in=names):
        if alerts and all(channel.name in alert.told for alert in alerts):
            continue
        if channel_send(channel=channel, title=title, text=text, link=link, event=body):
            for alert in alerts or []:
                alert_tell(alert=alert, channel=channel.name)


def run_notify(
    *, run: Run, event: str, node: str = "", detail: str = "", kept: bool = True, alerts: list[Alert] | None = None
) -> None:
    """Send an event of a run in `prod`. A run that is not `kept` has no page that a link can lead to."""
    if run.environment != PROD:
        return
    manifest = manifest_get(project=run.project, ref=run.commit)
    starter = f"trigger {run.trigger}" if run.trigger else run.created_by.label
    failed = [f"{item.node}: {item.error}" for item in run.nodes.filter(status=NodeExecution.Status.FAILED)]
    warned = [f"{item.node}: {item.label}: {item.detail}" for item in check_list_warned(run=run)]
    first = f"Run {run.id}, started by {starter}" if kept else f"Nothing is left to build for {starter}"
    lines = [first, detail, run.error, *failed, *warned]
    event_send(
        project=run.project,
        rules=manifest.notify if manifest else [],
        event=event,
        text="\n".join(line for line in lines if line),
        subject=node,
        run=str(run.id) if kept else "",
        node=node,
        trigger=run.trigger,
        alerts=alerts,
    )


def run_end_notify(*, run: Run) -> None:
    """What the end of a run in `prod` tells the channels. What they know and what goes on is not told again."""
    if run.environment != PROD:
        return
    alert_close(project=run.project, events=["run_slow"], subject=str(run.id))
    if run.status == Run.Status.CANCELLED:
        return
    if run.status == Run.Status.SUCCEEDED:
        run_recover(run=run)
        run_notify(run=run, event="run_succeeded")
    else:
        checks = run.nodes.filter(status=NodeExecution.Status.FAILED, error__startswith="checks failed").exists()
        event = "check_failed" if checks else "run_failed"
        alert = alert_open(project=run.project, event=event, subject=build_subject(run))
        run_notify(run=run, event=event, alerts=[alert])
    checks_warned_notify(run=run)


def run_recover(*, run: Run, kept: bool = True) -> None:
    """A build that failed before is good again: it succeeded, or somebody else has built everything meanwhile."""
    if run.environment == PROD and alert_close(project=run.project, events=FAILURES, subject=build_subject(run)):
        run_notify(run=run, event="run_recovered", kept=kept)


def checks_warned_notify(*, run: Run) -> None:
    """A check that goes on warning is told once, until it passes."""
    alerts = []
    for check in run.check_results.order_by("node", "index"):
        subject = f"{check.node}: {check.label}"
        if check.status == CheckResult.Status.PASSED:
            # Also with the severity `error`: a check that blocks can have a closer bound from which it warns.
            alert_close(project=run.project, events=["check_warned"], subject=subject)
        elif check.status == CheckResult.Status.FAILED and not check.blocks:
            alerts.append(alert_open(project=run.project, event="check_warned", subject=subject))
    if alerts:
        run_notify(run=run, event="check_warned", alerts=alerts)


def trigger_missed_notify(*, project: Project, rules: list[Notify], name: str, text: str) -> None:
    """Told once, until the trigger works again."""
    alert = alert_open(project=project, event="trigger_missed", subject=name)
    event_send(
        project=project,
        rules=rules,
        event="trigger_missed",
        text=text,
        subject=name,
        trigger=name,
        alerts=[alert],
    )


def dataset_age_notify(
    *, project: Project, rules: list[Notify], event: str, state: NodeState, text: str, alerts: list[Alert] | None = None
) -> None:
    """Say that a dataset is older than it promises, or that it is fresh again, and who answers for it."""
    folder = "models" if state.kind == Snapshot.Kind.MODEL else "datasets"
    event_send(
        project=project,
        rules=rules,
        event=event,
        text="\n".join(filter(None, [text, state.owner and f"Owner: {state.owner}"])),
        subject=state.node,
        node=state.node,
        page=f"{folder}/{state.node}?env={PROD}",
        alerts=alerts,
    )
