from collections.abc import Mapping
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.connections.models import SharedBinding, SharedConnection
from datenstrecke.connections.selectors import TESTED
from datenstrecke.connections.services.bindings import binding_fill
from datenstrecke.connections.services.connections import ConnectionTest
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.models import PROD, Project


@transaction.atomic
def shared_connection_set(
    *,
    name: str,
    description: str,
    everywhere: bool,
    projects: list[str],
    bindings: Mapping[str, Mapping[str, Any] | None],
    despite_projects: bool = False,
) -> SharedConnection:
    """Create or change a connection for several projects. A secret that is left out keeps its value.

    `despite_projects` says that a project that uses it may lose it.
    """
    connection = SharedConnection.objects.filter(name=name).first() or SharedConnection(name=name)
    connection.description, connection.everywhere = description, everywhere
    connection.full_clean()
    connection.save()
    known = {project.slug: project for project in Project.objects.filter(slug__in=projects)}
    if unknown := [slug for slug in projects if slug not in known]:
        raise ApplicationError(
            _("No project {unknown}"), code="unknown_project", values={"unknown": ", ".join(unknown)}
        )
    connection.projects.set(known.values())
    for kind, values in bindings.items():
        if values is None:
            connection.bindings.filter(kind=kind).delete()
        elif values.get("type") == "local":
            raise ApplicationError(_("A folder on the server belongs to one project"), code="invalid_connection")
        else:
            found = connection.bindings.filter(kind=kind).first()
            binding_fill(binding=found or SharedBinding(connection=connection, kind=kind), values=dict(values))
    lost = [*dict.fromkeys(item.connection.project.slug for item in connection.users if item.refusal)]
    if lost and not despite_projects:
        raise ApplicationError(
            _("{projects} would lose this connection"), code="in_use", values={"projects": ", ".join(lost)}
        )
    return connection


@transaction.atomic
def shared_connection_delete(*, connection: SharedConnection, despite_projects: bool = False) -> None:
    """Delete it with its secrets. Where a project has put it, the project has no binding afterwards."""
    users = [*dict.fromkeys(item.connection.project.slug for item in connection.users)]
    if users and not despite_projects:
        raise ApplicationError(
            _("{projects} would lose this connection"), code="in_use", values={"projects": ", ".join(users)}
        )
    connection.delete()


def shared_connection_test(*, connection: SharedConnection, kind: str) -> ConnectionTest:
    """List its root from a worker, in the Python environment of a project that may use it."""
    lent = Project.objects.all() if connection.everywhere else connection.projects.all()
    project = lent.order_by("slug").first()
    if project is None:
        message = _("Let a project use it first, because a test runs in the Python environment of a project")
        raise ApplicationError(message, code="no_project")
    tested, error, entries = {"connection": str(connection.id), "kind": kind}, "", 0
    try:
        listing = task_run(project=project, environment=PROD, task="browse", connection=TESTED, tested=tested)
        entries = len(listing["entries"])
    except ApplicationError as failure:
        if failure.code in ("pool_offline", "temporal_offline"):
            raise
        error = failure.message
    connection.bindings.filter(kind=kind).update(tested_at=timezone.now(), test_error=error[:500])
    return ConnectionTest(ok=not error, error=error, entries=entries)
