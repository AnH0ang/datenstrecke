import re

from django.db.models import QuerySet

from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def notebook_list(*, project: Project, ref: str) -> list[repositories.File]:
    files = repositories.file_list(project.folder, ref)
    return [file for file in files if file.path.startswith("notebooks/") and file.path.endswith(".py")]


def notebook_session_list(*, project: Project, environment: str) -> QuerySet[NotebookSession]:
    return NotebookSession.objects.filter(
        project=project, environment=environment, status__in=NotebookSession.ACTIVE
    ).select_related("owner")


def notebook_session_at(*, uri: str, user: User) -> NotebookSession | None:
    """The running session behind an address, if it belongs to the user."""
    found = re.match(r"/notebooks/([0-9a-f-]{36})(/|\?|$)", uri)
    if not found:
        return None
    return (
        NotebookSession.objects.filter(id=found[1], owner=user, status__in=NotebookSession.ACTIVE)
        .exclude(address="")
        .first()
    )
