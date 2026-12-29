from typing import Any

from django.db.models import QuerySet
from django.utils.translation import gettext_noop as _

from datenstrecke.common.utils import get_object
from datenstrecke.connections.models import Binding, Channel, Connection
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.payload import secret_name

BUILT_IN = "project"


def connection_list(*, project: Project) -> QuerySet[Connection]:
    return project.connections.prefetch_related("bindings").order_by("name")


def connection_users(*, project: Project) -> dict[str, list[str]]:
    """Connection to the datasets on `main` that live in it."""
    found: dict[str, list[str]] = {}
    for name, dataset in definition_get(project=project, ref=MAIN).datasets.items():
        if dataset.connection:
            found.setdefault(dataset.connection, []).append(name)
    return found


def connection_get(*, project: Project, name: str) -> Connection:
    return get_object(project.connections, name=name)


def environment_with(*, project: Project, kind: str) -> str:
    """An environment that uses the bindings of a kind: `prod`, or any branch."""
    if kind == Binding.Kind.PROD:
        return PROD
    branches = [branch.name for branch in repositories.branch_list(project.slug) if branch.name != MAIN]
    if not branches:
        raise ApplicationError(_("Create a branch first. Dev bindings are used on branches"), code="no_branch")
    return branches[0]


def channel_list(*, project: Project) -> QuerySet[Channel]:
    return project.channels.order_by("name")


def connection_resolve(*, project: Project, environment: str) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Bindings of one environment without secrets, and the secrets as environment variables."""
    kind = Binding.Kind.PROD if environment == PROD else Binding.Kind.DEV
    found: dict[str, dict[str, Any]] = {BUILT_IN: {"type": "local", "root": str(project.data_folder / "uploads")}}
    secrets: dict[str, str] = {}
    for connection in connection_list(project=project):
        binding = next((item for item in connection.bindings.all() if item.kind == kind), None)
        if binding:
            found[connection.name] = {"type": binding.type, **binding.config}
            secrets |= {secret_name(connection.name, field): value for field, value in binding.secrets.items()}
    return found, secrets
