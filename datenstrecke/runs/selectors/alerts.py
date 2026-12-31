import json

from datenstrecke.core.hashing import digest
from datenstrecke.projects.models import PROD
from datenstrecke.runs.models import Alert, Run

FAILURES = ["run_failed", "check_failed"]


def build_subject(run: Run) -> str:
    """Runs of the same build belong together: the same targets and the same parameters, whoever started them."""
    return digest(json.dumps([sorted(run.targets), run.params], sort_keys=True, default=str))


def problem_get(*, run: Run) -> Alert | None:
    """What is wrong with the build of a run, until it succeeds. Nobody looks after what fails on a branch but whoever
    works there."""
    if run.environment != PROD or run.status != Run.Status.FAILED:
        return None
    open_ones = run.project.alerts.filter(event__in=FAILURES, subject=build_subject(run)).select_related("assignee")
    # One that fails in two ways has two alerts, and both belong to the same person.
    return open_ones.order_by("-updated_at").first()
