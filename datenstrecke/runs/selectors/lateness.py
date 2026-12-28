from datetime import datetime, timedelta

from django.db.models import Q

from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.runs import durations_usual


def run_times(*, run: Run, now: datetime) -> tuple[timedelta, timedelta | None]:
    """How long a run has been working, and how long its steps usually take one after the other.

    The second is None when a step has never been built in `prod`, so that nobody can tell.
    """
    steps = run.nodes.filter(action=NodeExecution.Action.BUILD).values_list("node", flat=True)
    usual = durations_usual(project=run.project, nodes=[*steps], environment=PROD)
    known = timedelta(seconds=sum(usual.values())) if steps and len(usual) == len(steps) else None
    # Nothing works while a person decides.
    waited = [(approval.decided_at or now) - approval.created_at for approval in run.approvals.all()]
    return now - (run.started_at or run.created_at) - sum(waited, timedelta()), known


def run_overlaps(*, project: Project, trigger: str, at: datetime) -> bool:
    """Whether a run of a trigger was going on at a time, so that the schedule left that time out."""
    runs = project.runs.filter(environment=PROD, trigger=trigger, created_at__lte=at)
    return runs.filter(Q(finished_at__isnull=True) | Q(finished_at__gte=at)).exists()
