"""A report by email, after a build in `prod` that renewed its data.

An alert says that a report still has to reach somebody, and which channels have it. It is there from the end of the run
until everybody has the report, so that nobody gets it twice and nobody misses it because a mail server was away.
"""

from collections.abc import Iterator

import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.access.services.audit import audit_record
from datenstrecke.connections.models import Channel
from datenstrecke.connections.services.channels import channel_record, channel_send
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import MAIN, PROD
from datenstrecke.projects.selectors.projects import definition_get, environment_commit
from datenstrecke.reports.email.letter import letter_write
from datenstrecke.reports.loading import reports_load
from datenstrecke.reports.reading import ReportAnswer
from datenstrecke.reports.selectors import datasets_outdated, report_datasets, report_link, report_renewed
from datenstrecke.reports.services.numbers import report_run
from datenstrecke.runs.models import Alert, Run
from datenstrecke.runs.services.alerts import alert_open, alert_tell

logger = structlog.get_logger(__name__)

EVENT = "report_unsent"


def reports_dispatch(*, run: Run) -> None:
    """Send the reports whose data a run has renewed, and the ones that somebody still waits for. It never fails a run.

    Only what `main` says about a report counts, because nobody changes that without `flow:publish`.
    """
    if run.environment != PROD or run.status == Run.Status.CANCELLED:
        return
    try:
        # All alerts first. Whatever keeps one report from its way, the next run then knows of the others.
        for alert in [*reports_waiting(run=run)]:
            # The attempts for a report that did not arrive may still go on.
            temporal.workflow_start("report", str(alert.id), id=f"report:{alert.id}")
    except Exception:
        logger.exception("reports were not sent", run=str(run.id), project=run.project.slug)


def reports_waiting(*, run: Run) -> Iterator[Alert]:
    """The alerts of the reports that have to be sent after a run. New data takes the place of what did not arrive."""
    definition = definition_get(project=run.project, ref=MAIN)
    for name, found in reports_load(definition).items():
        if not found.report or not found.report.send_to:
            continue
        waiting = run.project.alerts.filter(event=EVENT, subject__startswith=f"{name}@").order_by("-created_at")
        datasets = report_datasets(report=found.report, definition=definition)
        if report_renewed(datasets=datasets, definition=definition, run=run):
            waiting.delete()
            yield alert_open(project=run.project, event=EVENT, subject=f"{name}@{run.id}")
        elif alert := waiting.first():
            yield alert


def report_send(*, alert_id: str) -> None:
    """Send a report to the channels that do not have it yet. Raises when it did not reach all of them."""
    alert = Alert.objects.select_related("project").filter(id=alert_id).first()
    if alert is None:
        # Everybody has it, or a later run has renewed the data again and sends it.
        return
    project, (name, run_id) = alert.project, alert.subject.split("@")
    run = Run.objects.select_related("project", "created_by").get(id=run_id)
    commit = environment_commit(project=project, environment=PROD)
    definition = definition_get(project=project, ref=commit)
    found = reports_load(definition).get(name)
    report = found.report if found else None
    wanted = project.channels.filter(kind=Channel.Kind.EMAIL, name__in=report.send_to if report else [])
    channels = [channel for channel in wanted.order_by("name") if channel.name not in alert.told]
    if report is None or not channels:
        alert.delete()
        return
    try:
        answer = ReportAnswer.model_validate(report_run(project=project, environment=PROD, name=name, commit=commit))
    except ApplicationError as error:
        for channel in channels:
            channel_record(channel=channel, failure=f"The report {name} has no numbers: {error.message}")
        raise
    datasets = sorted({dataset for item in answer.items for dataset in item.datasets})
    if not report_renewed(datasets=datasets, definition=definition, run=run):
        # A query has the name of a dataset in it, and reads another one.
        alert.delete()
        return
    letter = letter_write(
        report=report,
        answer=answer,
        project=project.slug,
        link=report_link(project=project, name=name),
        warnings=datasets_outdated(project=project, definition=definition, datasets=datasets),
    )
    for channel in channels:
        if channel_send(channel=channel, title=letter.subject, text=letter.text, html=letter.html, event={}):
            alert_tell(alert=alert, channel=channel.name)
            target = f"{name} to {channel.name}/{', '.join(datasets)}"
            audit_record(
                actor=run.created_by, operation="report_send", project=project.slug, environment=PROD, target=target
            )
    missing = [channel.name for channel in channels if channel.name not in alert.told]
    logger.info("report sent", project=project.slug, report=name, run=run_id, missing=len(missing))
    if missing:
        raise ApplicationError(
            _("The report {name} did not reach {missing}"),
            code="channel_failed",
            values={"name": name, "missing": ", ".join(missing)},
        )
    alert.delete()
