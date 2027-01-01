from collections import defaultdict
from datetime import timedelta

from django.db.models import QuerySet
from django.utils import timezone

from datenstrecke.projects.models import Project
from datenstrecke.runs.models import CheckResult, Run
from datenstrecke.runs.selectors.snapshots import snapshot_current
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.snapshots.proposals import Proposal, proposals


def checks_latest(*, project: Project, environment: str, node: str = "") -> dict[str, list[CheckResult]]:
    """The results of the newest run of every dataset."""
    results = CheckResult.objects.filter(project=project, environment=environment)
    if node:
        results = results.filter(node=node)
    newest = dict(results.order_by("node", "-created_at").distinct("node").values_list("node", "run_id"))
    found: dict[str, list[CheckResult]] = defaultdict(list)
    for result in results.filter(run_id__in=set(newest.values())).order_by("node", "index"):
        if result.run_id == newest.get(result.node):
            found[result.node].append(result)
    return found


def check_history(*, project: Project, environment: str, node: str = "", days: int = 30) -> QuerySet[CheckResult]:
    results = CheckResult.objects.filter(
        project=project, environment=environment, created_at__gte=timezone.now() - timedelta(days=days)
    )
    return (results.filter(node=node) if node else results).order_by("created_at")


def check_list_warned(*, run: Run) -> QuerySet[CheckResult]:
    """The checks that failed in a run without stopping anything."""
    warned = run.check_results.filter(severity=CheckResult.Severity.WARN, status=CheckResult.Status.FAILED)
    return warned.order_by("node", "index")


def check_proposals(*, project: Project, environment: str, node: str) -> list[Proposal]:
    """Checks that fit the current snapshot of a dataset. Without a snapshot, nothing is known."""
    snapshot = snapshot_current(project=project, environment=environment, node=node)
    return proposals(Manifest.model_validate(snapshot.manifest)) if snapshot else []
