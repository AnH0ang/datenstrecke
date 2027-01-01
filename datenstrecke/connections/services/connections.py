import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.connections.models import Binding, Connection
from datenstrecke.connections.selectors import BUILT_IN, connection_list, environment_with, shared_connection_list_lent
from datenstrecke.connections.services.bindings import binding_fill
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.models import Project


@transaction.atomic
def connection_set(
    *, project: Project, name: str, description: str, bindings: Mapping[str, Mapping[str, Any] | None]
) -> Connection:
    """Create or change a connection. A secret that is left out keeps its value."""
    if name == BUILT_IN:
        raise ApplicationError(_("`project` is built in. Upload files to it instead"), code="reserved_name")
    connection = Connection.objects.filter(project=project, name=name).first() or Connection(project=project, name=name)
    connection.description = description
    connection.full_clean()
    connection.save()
    for kind, values in bindings.items():
        if values is None:
            connection.bindings.filter(kind=kind).delete()
        elif values.get("shared"):
            connection_binding_share(connection=connection, kind=kind, name=str(values["shared"]))
        else:
            connection_binding_set(connection=connection, kind=kind, values=dict(values))
    return connection


def connection_binding_set(*, connection: Connection, kind: str, values: dict[str, Any]) -> Binding:
    if values.get("type") == "local":
        values["root"] = local_root_resolve(project=connection.project, given=str(values.get("root", "")))
    binding = connection.bindings.filter(kind=kind).first() or Binding(connection=connection, kind=kind)
    binding.shared = None
    return binding_fill(binding=binding, values=values)


def connection_binding_share(*, connection: Connection, kind: str, name: str) -> Binding:
    """Let a shared connection stand in for settings of its own. It says the same about one that is not there."""
    lent = shared_connection_list_lent(project=connection.project)
    shared = next((item for item in lent if item.name == name), None)
    if shared is None:
        raise ApplicationError(
            _("This project may use no shared connection {name}"), code="unknown_connection", values={"name": name}
        )
    if all(item.kind != kind for item in shared.bindings.all()):
        raise ApplicationError(
            _("The shared connection {name} has nothing for {kind}"),
            code="no_binding",
            values={"name": name, "kind": kind},
        )
    binding = connection.bindings.filter(kind=kind).first() or Binding(connection=connection, kind=kind)
    binding.shared, binding.type, binding.config, binding.secrets = shared, "", {}, {}
    binding.tested_at, binding.test_error = None, ""
    binding.full_clean()
    binding.save()
    return binding


@transaction.atomic
def connections_copy(*, source: Project, target: Project) -> list[str]:
    """Give a project the connections of another one, without their secrets. Returns the names of those that had some.

    What leads into the data folder of the one leads into the data folder of the other afterwards.
    """
    before, after = (str(project.data_folder.resolve()) for project in (source, target))
    folder = re.compile(rf"{re.escape(before)}(?=/|$)")
    secret = []
    for connection in connection_list(project=source):
        copy = Connection(project=target, name=connection.name, description=connection.description)
        copy.full_clean()
        copy.save()
        for binding in connection.bindings.all():
            config = {
                name: folder.sub(lambda _: after, value) if isinstance(value, str) else value
                for name, value in binding.settings.items()
            }
            if binding.type == "local":
                Path(config["root"]).mkdir(parents=True, exist_ok=True)
            copied = Binding(
                connection=copy, kind=binding.kind, type=binding.type, config=config, shared=binding.shared
            )
            copied.full_clean()
            copied.save()
        if any(binding.secret_names for binding in connection.bindings.all()):
            secret.append(connection.name)
    return secret


def local_root_resolve(*, project: Project, given: str) -> str:
    """A `local` connection stays inside the data folder of its project, or it could read every other one."""
    base = project.data_folder.resolve()
    root = (base / given.strip("/")).resolve() if not given.startswith(str(base)) else Path(given).resolve()
    if not root.is_relative_to(base):
        raise ApplicationError(_("The folder must stay inside the data folder of the project"), code="invalid_path")
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


@transaction.atomic
def connection_delete(*, connection: Connection) -> None:
    connection.delete()


@dataclass(frozen=True)
class ConnectionTest:
    ok: bool
    error: str
    entries: int


def connection_test(*, connection: Connection, kind: str) -> ConnectionTest:
    """List the root of a connection from a worker, and remember how it ended."""
    environment, error, entries = environment_with(project=connection.project, kind=kind), "", 0
    try:
        listing = task_run(
            project=connection.project, environment=environment, task="browse", connection=connection.name
        )
        entries = len(listing["entries"])
    except ApplicationError as failure:
        if failure.code in ("pool_offline", "temporal_offline"):
            # This says nothing about the connection.
            raise
        error = failure.message
    connection.bindings.filter(kind=kind).update(tested_at=timezone.now(), test_error=error[:500])
    return ConnectionTest(ok=not error, error=error, entries=entries)
