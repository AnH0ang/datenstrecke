"""What is wrong in `prod` and was told. An alert is open until it is over, so that nobody hears the same twice."""

from uuid import UUID

import structlog
from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.access.selectors.colleagues import colleague_list
from datenstrecke.authentication.services.invitations import giver_name
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.mail import person_tell
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors.projects import run_link
from datenstrecke.runs.models import Alert, Run
from datenstrecke.runs.selectors.alerts import FAILURES, build_subject, problem_get
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def alert_open(*, project: Project, event: str, subject: str) -> Alert:
    """The alert about a subject, which may be open already."""
    # Two runs can end at once, which only `get_or_create` survives.
    return Alert.objects.get_or_create(project=project, event=event, subject=subject[:300])[0]


def alert_close(*, project: Project, events: list[str], subject: str) -> bool:
    """It is over. Says whether there was an alert, which only one of two runs that end at once is told."""
    deleted, _ = Alert.objects.filter(project=project, event__in=events, subject=subject[:300]).delete()
    return deleted > 0


def alert_tell(*, alert: Alert, channel: str) -> None:
    """Remember that a channel took the message."""
    if channel not in alert.told:
        alert.told.append(channel)
        alert.save(update_fields=["told", "updated_at"])


@transaction.atomic
def failure_open(*, run: Run, event: str) -> Alert:
    """The alert about a build that has failed. Whoever looks after it keeps it, also if it fails in another way."""
    alert = alert_open(project=run.project, event=event, subject=build_subject(run))
    others = run.project.alerts.filter(event__in=FAILURES, subject=alert.subject).exclude(id=alert.id)
    known = others.exclude(assignee=None).first()
    data = {"run": run, "assignee": alert.assignee or (known.assignee if known else None)}
    model_update(instance=alert, fields=[*data], data=data)
    return alert


@transaction.atomic
def failure_assign(*, run: Run, assignee: UUID | None, actor: User) -> Alert:
    """Say who looks after a build that goes on failing in `prod`, or that nobody does."""
    alert = problem_get(run=run)
    if alert is None:
        raise ApplicationError(_("This build does not fail in prod any more"), code="not_failing")
    person = None
    if assignee:
        people = {item.user.id: item for item in colleague_list(project=run.project, user=actor)}
        if assignee not in people or not people[assignee].can_see_runs:
            raise ApplicationError(_("Choose somebody who may see the runs of prod"), code="no_assignee")
        person = people[assignee].user
    before = alert.assignee
    for item in run.project.alerts.filter(event__in=FAILURES, subject=alert.subject):
        model_update(instance=item, fields=["assignee"], data={"assignee": person})
    logger.info("failure assigned", project=run.project.slug, run=str(run.id), assignee=str(assignee))
    if person and person not in (actor, before):
        slug = run.project.slug
        person_tell(
            person=person,
            subject=f"A failed run in {slug} is yours",
            text=f"{giver_name(actor)} asks you to look after a build that fails in prod of the project {slug}.",
            button="Open the run",
            link=run_link(project=run.project, run=str(run.id)),
        )
    alert.refresh_from_db()
    return alert


@transaction.atomic
def failure_settle(*, run: Run) -> None:
    """A failure is done with, although the same build has not succeeded since. The next one that fails is new."""
    if problem_get(run=run) is None:
        raise ApplicationError(_("This build does not fail in prod any more"), code="not_failing")
    alert_close(project=run.project, events=FAILURES, subject=build_subject(run))
