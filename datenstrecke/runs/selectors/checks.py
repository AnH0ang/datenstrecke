from collections import defaultdict
from datetime import timedelta

from django.db.models import OuterRef, QuerySet, Subquery
from django.utils import timezone

from datenstrecke.projects.models import Project
from datenstrecke.runs.models import CheckResult


def checks_latest(*, project: Project, environment: str, node: str = "") -> dict[str, list[CheckResult]]:
    """The results of the newest run of every dataset."""
    results = CheckResult.objects.filter(project=project, environment=environment)
    if node:
        results = results.filter(node=node)
    newest = results.filter(node=OuterRef("node")).order_by("-created_at").values("run_id")[:1]
    found: dict[str, list[CheckResult]] = defaultdict(list)
    for result in results.filter(run_id=Subquery(newest)).order_by("node", "index"):
        found[result.node].append(result)
    return found


def check_history(*, project: Project, environment: str, node: str = "", days: int = 30) -> QuerySet[CheckResult]:
    results = CheckResult.objects.filter(
        project=project, environment=environment, created_at__gte=timezone.now() - timedelta(days=days)
    )
    return (results.filter(node=node) if node else results).order_by("created_at")
