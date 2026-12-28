import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from django.core.mail import mailers, send_mail
from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from datenstrecke.common.services import model_update
from datenstrecke.connections.models import Binding, Channel, Connection
from datenstrecke.connections.selectors import BUILT_IN, connection_list, environment_with
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.connections import BaseConnection
from datenstrecke.engine.payload import secret_name
from datenstrecke.flows.services import task_run
from datenstrecke.projects.models import Project

logger = structlog.get_logger(__name__)


@transaction.atomic
def connection_set(
    *, project: Project, name: str, description: str, bindings: Mapping[str, Mapping[str, Any] | None]
) -> Connection:
    """Create or change a connection. A secret that is left out keeps its value."""
    if name == BUILT_IN:
        raise ApplicationError("`project` is built in. Upload files to it instead", code="reserved_name")
    connection = Connection.objects.filter(project=project, name=name).first() or Connection(project=project, name=name)
    connection.description = description
    connection.full_clean()
    connection.save()
    for kind, values in bindings.items():
        if values is None:
            connection.bindings.filter(kind=kind).delete()
        else:
            connection_binding_set(connection=connection, kind=kind, values=dict(values))
    names = {secret_name(other.name, "") for other in project.connections.exclude(id=connection.id)}
    if secret_name(name, "") in names:
        raise ApplicationError(f"{name} is too close to the name of another connection", code="reserved_name")
    return connection


def connection_binding_set(*, connection: Connection, kind: str, values: dict[str, Any]) -> Binding:
    type_name = values.pop("type", "")
    if type_name not in BaseConnection.registry:
        raise ApplicationError(f"Unknown connection type {type_name}", code="unknown_type")
    if type_name == "local":
        values["root"] = local_root_resolve(project=connection.project, given=str(values.get("root", "")))
    secret_fields = BaseConnection.registry[type_name].secrets
    binding = connection.bindings.filter(kind=kind).first() or Binding(connection=connection, kind=kind)
    kept = dict(binding.secrets) if binding.type == type_name else {}
    given = {field: values.pop(field) for field in secret_fields if field in values}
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
                for name, value in binding.config.items()
            }
            if binding.type == "local":
                Path(config["root"]).mkdir(parents=True, exist_ok=True)
            copied = Binding(connection=copy, kind=binding.kind, type=binding.type, config=config)
            copied.full_clean()
            copied.save()
        if any(binding.secrets for binding in connection.bindings.all()):
            secret.append(connection.name)
    return secret


def local_root_resolve(*, project: Project, given: str) -> str:
    """A `local` connection stays inside the data folder of its project, or it could read every other one."""
    base = project.data_folder.resolve()
    root = (base / given.strip("/")).resolve() if not given.startswith(str(base)) else Path(given).resolve()
    if not root.is_relative_to(base):
        raise ApplicationError("The folder must stay inside the data folder of the project", code="invalid_path")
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
def channel_set(*, project: Project, name: str, kind: str, target: str, url: str) -> Channel:
    channel = Channel.objects.filter(project=project, name=name).first() or Channel(project=project, name=name)
    if kind == Channel.Kind.EMAIL:
        if "@" not in target:
            raise ApplicationError("Give an e-mail address", code="invalid_channel")
        channel.target, channel.secrets = target, {}
    else:
        address = url or channel.secrets.get("url", "")
        parts = urlsplit(address)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ApplicationError("Give the address of the webhook", code="invalid_channel")
        # The address of a webhook is its password, so only the host is shown.
        channel.target, channel.secrets = parts.hostname, {"url": address}
    channel.kind = kind
    channel.full_clean()
    channel.save()
    return channel


@transaction.atomic
def channel_delete(*, channel: Channel) -> None:
    channel.delete()


def channel_send(*, channel: Channel, title: str, text: str, event: dict[str, Any]) -> bool:
    """Send one message. A failure is recorded on the channel and never fails a run."""
    failure = ""
    try:
        if channel.kind == Channel.Kind.EMAIL:
            if "default" not in mailers:
                raise OSError("No mail server is set up. An administrator can set SMTP_HOST")
            send_mail(title, text, None, [channel.target])
        else:
            slack = channel.kind == Channel.Kind.SLACK
            body = {"text": f"*{title}*\n{text}"} if slack else {"title": title, "text": text, **event}
            response = httpx.post(channel.secrets["url"], json=body, timeout=10, follow_redirects=True)
            if response.is_error:
                # `raise_for_status` would put the address into the message, and the address is a secret.
                raise OSError(f"The channel answered {response.status_code} {response.reason_phrase}")
    except (OSError, httpx.HTTPError, httpx.InvalidURL) as error:
        # The errors of `smtplib` are an `OSError` too.
        logger.warning("channel failed", channel=channel.name, error=str(error))
        failure = str(error)[:500]
    values = {"sent_at": timezone.now(), "send_error": failure}
    model_update(instance=channel, fields=["sent_at", "send_error"], data=values)
    return not failure
