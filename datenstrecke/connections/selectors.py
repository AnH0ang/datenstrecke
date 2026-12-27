from typing import Any

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from datenstrecke.connections.models import Channel, Connection
from datenstrecke.engine.payload import secret_name
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import definition_get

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
    return get_object_or_404(project.connections, name=name)


def channel_list(*, project: Project) -> QuerySet[Channel]:
    return project.channels.order_by("name")


def connection_resolve(*, project: Project, environment: str) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Bindings of one environment without secrets, and the secrets as environment variables."""
    kind = "prod" if environment == PROD else "dev"
    found: dict[str, dict[str, Any]] = {BUILT_IN: {"type": "local", "root": str(project.data_folder / "uploads")}}
    secrets: dict[str, str] = {}
    for connection in connection_list(project=project):
        binding = next((item for item in connection.bindings.all() if item.kind == kind), None)
        if binding:
            found[connection.name] = {"type": binding.type, **binding.config}
            secrets |= {secret_name(connection.name, field): value for field, value in binding.secrets.items()}
    return found, secrets
