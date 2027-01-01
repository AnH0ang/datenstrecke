from typing import Any

from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.models import Project


def report_run(
    *,
    project: Project,
    environment: str,
    name: str,
    commit: str = "",
    choices: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The numbers of a report, computed from what the environment holds now. `choices` are what a reader filters by."""
    return task_run(
        project=project, environment=environment, commit=commit, task="report", report=name, choices=choices or []
    )


def report_draft_run(*, project: Project, environment: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """The numbers of items as they are being edited."""
    return task_run(project=project, environment=environment, task="draft", items=items)
