from typing import Any

from datenstrecke.flows.selectors import overrides_check
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project


def check_run(*, project: Project, environment: str, overrides: dict[str, str]) -> dict[str, Any]:
    """Diagnostics, derived schemas and the state of every step, for the files as they are being edited."""
    return task_run(project=project, environment=environment, task="inspect", overrides=overrides_check(overrides))


def flow_tests_run(
    *, project: Project, environment: str, ref: str = "", overrides: dict[str, str] | None = None
) -> dict[str, Any]:
    """The flow tests of a branch, or of one of its commits, against their fixtures.

    `overrides` are flows, tests and fixtures that are not saved yet, to try a test before it is.
    """
    commit = repositories.commit_get(project.folder, ref).id if ref else ""
    unsaved = overrides_check(overrides or {}, tests=True)
    return task_run(project=project, environment=environment, commit=commit, task="test", overrides=unsaved)
