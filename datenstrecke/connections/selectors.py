from typing import Any

from django.db.models import QuerySet
from django.utils.translation import gettext_noop as _

from datenstrecke.common.utils import get_object
from datenstrecke.connections.models import Binding, Channel, Connection, SharedBinding, SharedConnection
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import definition_get

BUILT_IN = "project"
TESTED = "@tested"
"""The name of a shared connection while it is tested. No project can have one like that."""


def connection_list(*, project: Project) -> QuerySet[Connection]:
    shared = ("bindings__shared__bindings", "bindings__shared__projects", "bindings__connection__project")
    return project.connections.prefetch_related("bindings", *shared).order_by("name")


def connections_described(*, project: Project) -> list[dict[str, Any]]:
    """The connections of a project without their secrets, only with the names of those that are set."""
    return [
        {
            "name": connection.name,
            "description": connection.description,
            "bindings": {
                binding.kind: {
                    "type": binding.type,
                    "settings": binding.settings,
                    "secrets": binding.secret_names,
                    "shared": binding.shared.name if binding.shared else "",
                }
                for binding in connection.bindings.all()
            },
        }
        for connection in connection_list(project=project)
    ]


def shared_connection_list() -> QuerySet[SharedConnection]:
    related = ("bindings", "projects", "used_in__connection__project")
    return SharedConnection.objects.prefetch_related(*related).order_by("name")


def shared_connection_list_lent(*, project: Project) -> list[SharedConnection]:
    """The ones that a project may use. It learns nothing of any other one."""
    return [item for item in shared_connection_list() if item.lent_to(project)]


def shared_connection_get(*, name: str) -> SharedConnection:
    return get_object(shared_connection_list(), name=name)


def connections_refused(*, project: Project) -> list[str]:
    """The connections that lead nowhere, because an administrator would have to let the project use them."""
    found = connection_list(project=project)
    return [item.name for item in found if any(binding.refusal for binding in item.bindings.all())]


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
    branches = [branch.name for branch in repositories.branch_list(project.folder) if branch.name != MAIN]
    if not branches:
        raise ApplicationError(_("Create a branch first. Dev bindings are used on branches"), code="no_branch")
    return branches[0]


def channel_list(*, project: Project) -> QuerySet[Channel]:
    return project.channels.order_by("name")


def connection_resolve(
    *, project: Project, environment: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, str]]]:
    """Bindings of one environment without secrets, and the secrets of each connection, by field.

    A shared connection comes under the name that the project has for it, so nothing in its files says where it is from.
    """
    kind = Binding.Kind.PROD if environment == PROD else Binding.Kind.DEV
    found: dict[str, dict[str, Any]] = {BUILT_IN: {"type": "local", "root": str(project.data_folder / "uploads")}}
    secrets: dict[str, dict[str, str]] = {}
    for connection in connection_list(project=project):
        binding = next((item for item in connection.bindings.all() if item.kind == kind), None)
        if binding and binding.source:
            found[connection.name] = {"type": binding.source.type, **binding.source.config}
            if binding.source.secrets:
                secrets[connection.name] = binding.source.secrets
        elif binding:
            found[connection.name] = {"type": "", "refusal": binding.refusal}
    return found, secrets


def shared_binding_resolve(
    *, connection: str, kind: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, str]]]:
    """What a shared connection has for one kind of environment, to test it before any project uses it."""
    binding = get_object(SharedBinding, connection_id=connection, kind=kind)
    return {TESTED: {"type": binding.type, **binding.config}}, {TESTED: binding.secrets}
