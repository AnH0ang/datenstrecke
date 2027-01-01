from dataclasses import dataclass

from datenstrecke.access.selectors.places import project_list_readable
from datenstrecke.authentication.models import Token
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import Approval, Run
from datenstrecke.runs.selectors.checks import checks_latest
from datenstrecke.users.models import User


@dataclass(frozen=True)
class ProjectHealth:
    last_run: Run | None
    failing_checks: int
    waiting: int


def project_health(*, project: Project, environment: str = PROD) -> ProjectHealth:
    checks = checks_latest(project=project, environment=environment)
    failing = [check for group in checks.values() for check in group if check.blocks]
    runs = Run.objects.filter(project=project, environment=environment).defer("plan")
    return ProjectHealth(
        last_run=runs.order_by("-created_at").first(),
        failing_checks=len(failing),
        waiting=Approval.objects.filter(
            run__project=project, run__environment=environment, status=Approval.Status.WAITING
        ).count(),
    )


@dataclass(frozen=True)
class ProjectOverview:
    project: Project
    health: ProjectHealth


def project_overview_list(*, user: User, token: Token | None = None) -> list[ProjectOverview]:
    """The projects that somebody can see, each with the health of `prod`."""
    projects = project_list_readable(user=user, token=token).order_by("slug")
    return [ProjectOverview(project, project_health(project=project)) for project in projects]
