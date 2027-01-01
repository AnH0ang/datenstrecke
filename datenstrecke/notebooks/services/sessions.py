import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.organizations.limits import limits_get
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.services.limits import limit_compute_check
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project, branch_of
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def session_limits_check(*, organization: Organization) -> None:
    limit_compute_check(organization=organization)
    limit = limits_get(organization=organization).notebooks
    active = NotebookSession.objects.filter(project__organization=organization, status__in=NotebookSession.ACTIVE)
    if limit is not None and active.count() >= limit:
        raise ApplicationError(
            _("{name} may have {limit} notebook sessions at once. Stop one of them first"),
            code="limit_notebooks",
            values={"name": organization.name, "limit": limit},
        )


@transaction.atomic
def notebook_session_start(
    *, project: Project, environment: str, path: str, actor: User, theme: str = NotebookSession.Theme.SYSTEM
) -> NotebookSession:
    repositories.file_read(project.folder, branch_of(environment), path)
    maker = actor.token_maker
    running = NotebookSession.objects.filter(
        project=project,
        environment=environment,
        path=path,
        owner=actor,
        token_maker=maker,
        status__in=NotebookSession.ACTIVE,
    ).first()
    if running:
        return running
    session_limits_check(organization=project.organization)
    session = NotebookSession(
        project=project, environment=environment, path=path, owner=actor, token_maker=maker, theme=theme
    )
    session.full_clean()
    session.save()
    transaction.on_commit(lambda: notebook_session_launch(session=session))
    return session


def notebook_session_launch(*, session: NotebookSession) -> None:
    try:
        temporal.workflow_start(
            "notebook",
            str(session.id),
            id=f"notebook:{session.id}",
            pool=temporal.NOTEBOOKS,
            fair=session.project.space,
        )
    except ApplicationError as error:
        # Without this the session counts as active for ever, and nobody can start another one.
        notebook_session_end(session=session, status=NotebookSession.Status.FAILED, error=error.message)
        raise


def notebook_session_stop(*, session: NotebookSession) -> NotebookSession:
    if session.status not in NotebookSession.ACTIVE:
        raise ApplicationError(_("The session has already stopped"), code="session_ended")
    temporal.workflow_cancel(f"notebook:{session.id}")
    return session


def notebook_session_end(*, session: NotebookSession, status: str, error: str = "", commit: str = "") -> None:
    data = {"status": status, "error": error[:500], "commit": commit, "ended_at": timezone.now(), "address": ""}
    model_update(instance=session, fields=[*data], data=data)
    log = logger.bind(session=str(session.id), project=session.project.slug, status=status)
    if error:
        log.warning("notebook session ended", error=session.error)
    else:
        log.info("notebook session ended")


def notebook_session_fail(*, session_id: str, error: str) -> None:
    """For a worker that stopped in the middle. Without this, the session would count as active for ever."""
    session = NotebookSession.objects.select_related("project").get(id=session_id)
    if session.status in NotebookSession.ACTIVE:
        notebook_session_end(session=session, status=NotebookSession.Status.FAILED, error=error)
