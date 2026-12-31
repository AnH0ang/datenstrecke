import re
from datetime import timedelta
from urllib.parse import urlencode
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db.models import QuerySet

from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project


def notebook_list(*, project: Project, ref: str) -> list[repositories.File]:
    files = repositories.file_list(project.folder, ref)
    return [file for file in files if file.path.startswith("notebooks/") and file.path.endswith(".py")]


def notebook_session_list(*, project: Project, environment: str) -> QuerySet[NotebookSession]:
    return NotebookSession.objects.filter(
        project=project, environment=environment, status__in=NotebookSession.ACTIVE
    ).select_related("owner")


TICKET, COOKIE = "ticket", "notebook"
"""What a request to the domain of the notebooks shows: at first a ticket from the Studio, and then a cookie."""


def pass_make(*, session: NotebookSession, kind: str) -> str:
    """Proof that somebody may open a session, for a domain that does not know who is signed in."""
    return signing.dumps(str(session.id), salt=f"notebook-{kind}")


def pass_check(*, session: NotebookSession, kind: str, text: str) -> bool:
    age = timedelta(minutes=1) if kind == TICKET else timedelta(hours=12)
    try:
        return signing.loads(text, salt=f"notebook-{kind}", max_age=age) == str(session.id)
    except signing.BadSignature:
        return False


def notebook_session_at(*, uri: str) -> NotebookSession | None:
    """The running session behind an address."""
    found = re.match(r"/notebooks/([0-9a-f-]{36})(/|\?|$)", uri)
    if not found:
        return None
    running = NotebookSession.objects.filter(id=found[1], status__in=NotebookSession.ACTIVE)
    return running.exclude(address="").select_related("owner").first()


def notebook_host_known(*, host: str) -> bool:
    """Whether somebody has a notebook open at a name below the domain of the notebooks. The proxy asks before it gets a
    certificate for one, or strangers could make it ask for thousands."""
    label, _, domain = host.partition(".")
    if not settings.NOTEBOOK_HOST or domain != settings.NOTEBOOK_HOST.partition(":")[0]:
        return False
    if not re.fullmatch(r"[0-9a-f]{32}", label):
        return False
    return NotebookSession.objects.filter(owner_id=UUID(label), status__in=NotebookSession.ACTIVE).exists()


def notebook_session_open(*, session: NotebookSession) -> str:
    """The address that opens a session in the browser. With a domain of its own, it has a ticket for a minute."""
    if not settings.NOTEBOOK_HOST:
        return session.url
    query = urlencode({TICKET: pass_make(session=session, kind=TICKET)})
    return f"{session.origin}{session.url}?{query}"
