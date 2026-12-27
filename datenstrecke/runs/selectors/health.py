from dataclasses import dataclass

from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import Approval, Run
from datenstrecke.runs.selectors.checks import checks_latest


@dataclass(frozen=True)
class ProjectHealth:
    last_run: Run | None
    failing_checks: int
    waiting: int


def project_health(*, project: Project, environment: str = PROD) -> ProjectHealth:
    checks = checks_latest(project=project, environment=environment)
    failing = [c for group in checks.values() for c in group if c.status == "failed" and c.severity == "error"]
    return ProjectHealth(
        last_run=Run.objects.filter(project=project, environment=environment).order_by("-created_at").first(),
        failing_checks=len(failing),
        waiting=Approval.objects.filter(run__project=project, run__environment=environment, status="waiting").count(),
    )
