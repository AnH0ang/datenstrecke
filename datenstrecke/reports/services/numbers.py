from typing import Any

from datenstrecke.flows.services import task_run
from datenstrecke.projects.models import Project


def report_run(*, project: Project, environment: str, name: str, commit: str = "") -> dict[str, Any]:
    """The numbers of a report, computed from what the environment holds now."""
    return task_run(project=project, environment=environment, commit=commit, task="report", report=name)
