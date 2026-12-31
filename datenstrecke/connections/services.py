import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from anymail.exceptions import AnymailError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _
from pydantic import ValidationError

from datenstrecke.common.services import model_update
from datenstrecke.connections.channels import BaseChannelKind, Message
from datenstrecke.connections.models import (
    BaseBinding,
    Binding,
    Channel,
    Connection,
    SharedBinding,
    SharedConnection,
)
from datenstrecke.connections.selectors import (
    BUILT_IN,
    TESTED,
    connection_list,
    environment_with,
    shared_connection_list_lent,
)
from datenstrecke.connections.types import BaseConnection
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.plugins import broken_shown
from datenstrecke.flows.services import task_run
from datenstrecke.integrations.outgoing import address_check
from datenstrecke.projects.models import PROD, Project

logger = structlog.get_logger(__name__)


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


def binding_fill[T: BaseBinding](*, binding: T, values: dict[str, Any]) -> T:
    """Give a binding its settings and its secrets. A secret that is left out keeps its value.

    It does so only as long as it goes to the same place. Or whoever may change a connection, but never see what it
    signs in with, could have it sent to a server of their own. An empty secret says that there is none any more.
    """
    type_name = values.pop("type", "")
    if type_name not in BaseConnection.registry:
        raise ApplicationError(
            _("Unknown connection type {type_name}{value}"),
            code="unknown_type",
            values={"type_name": type_name, "value": broken_shown()},
        )
    kind = BaseConnection.registry[type_name]
    before, kept = binding.apart() if binding.type == type_name else ({}, {})
    given = {field: values.pop(field) for field in kind.secrets if field in values}
    if any(kind.apart(values)[1].values()):
        message = _("Everybody can see the address. The password belongs into the field for it, which is encrypted")
        raise ApplicationError(message, code="invalid_connection")
    if kept and kind.leads(values) != kind.leads(before):
        if missing := sorted(kept.keys() - given.keys()):
            again = ", ".join(name.replace("_", " ") for name in missing)
            message = _("The connection leads somewhere else now, so its secrets have to be given again: {again}")
            raise ApplicationError(message, code="secrets_needed", values={"again": again})
        kept = {}
    secrets = {**kept, **{field: value for field, value in given.items() if value}}
    try:
        BaseConnection.parse({"type": type_name, **values, **secrets})
    except ValidationError as error:
        first = error.errors()[0]
        field = f"{first['loc'][-1]}: " if first["loc"] else ""
        raise ApplicationError(field + first["msg"].removeprefix("Value error, "), code="invalid_connection") from error
    binding.type, binding.config, binding.secrets = type_name, values, secrets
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


@transaction.atomic
def channel_set(*, project: Project, name: str, kind: str, target: str, url: str) -> Channel:
    channel = Channel.objects.filter(project=project, name=name).first() or Channel(project=project, name=name)
    if kind == Channel.Kind.EMAIL:
        if "@" not in target:
            raise ApplicationError(_("Give an e-mail address"), code="invalid_channel")
        channel.target, channel.secrets = target, {}
    else:
        address = url or channel.secrets.get("url", "")
        parts = urlsplit(address)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ApplicationError(_("Give the address of the webhook"), code="invalid_channel")
        address_check(address)
        # The address of a webhook is its password, so only the host is shown.
        channel.target, channel.secrets = parts.hostname, {"url": address}
    channel.kind = kind
    channel.full_clean()
    channel.save()
    return channel


@transaction.atomic
def channel_delete(*, channel: Channel) -> None:
    channel.delete()


def channel_send(
    *, channel: Channel, title: str, text: str, event: dict[str, Any], link: str = "", html: str = ""
) -> bool:
    """Send one message. A failure is recorded on the channel and never fails a run."""
    message, failure = Message(title=title, text=text, link=link, html=html, event=event), ""
    try:
        kind = BaseChannelKind.registry[channel.kind]
        kind.send(target=channel.target, url=channel.secrets.get("url", ""), message=message)
    except (AnymailError, ApplicationError, OSError, ValueError, httpx.HTTPError, httpx.InvalidURL) as error:
        # The errors of `smtplib` are an `OSError` too, and an address that no mail can go to is a `ValueError`.
        failure = str(error)
    channel_record(channel=channel, failure=failure)
    return not failure


def channel_record(*, channel: Channel, failure: str) -> None:
    """Remember how the last message ended, also one that there was nothing to send for."""
    if failure:
        logger.warning("channel failed", channel=channel.name, error=failure)
    values = {"sent_at": timezone.now(), "send_error": failure[:500]}
    model_update(instance=channel, fields=["sent_at", "send_error"], data=values)
