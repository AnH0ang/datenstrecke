"""What is wrong in `prod` and was told. An alert is open until it is over, so that nobody hears the same twice."""

import json

from datenstrecke.engine.hashing import digest
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import Alert, Run


def build_subject(run: Run) -> str:
    """Runs of the same build belong together: the same targets and the same parameters, whoever started them."""
    return digest(json.dumps([sorted(run.targets), run.params], sort_keys=True, default=str))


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
