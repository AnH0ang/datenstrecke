import json
import smtplib
import urllib.error
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import structlog
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from datenstrecke.connections.models import Binding, Channel, Connection
from datenstrecke.connections.selectors import BUILT_IN
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.connections import Connection as ConnectionSpec
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.runtime import secret_name
from datenstrecke.projects.models import Project
from datenstrecke.projects.services import data_folder

SPEC = member_adapter(ConnectionSpec)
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
            binding_set(connection=connection, kind=kind, values=dict(values))
    names = {secret_name(other.name, "") for other in project.connections.exclude(id=connection.id)}
    if secret_name(name, "") in names:
        raise ApplicationError(f"{name} is too close to the name of another connection", code="reserved_name")
    return connection


def binding_set(*, connection: Connection, kind: str, values: dict[str, Any]) -> Binding:
    type_name = values.pop("type", "")
    if type_name not in ConnectionSpec.registry:
        raise ApplicationError(f"Unknown connection type {type_name}", code="unknown_type")
    if type_name == "local":
        values["root"] = local_root(connection.project, str(values.get("root", "")))
    secret_fields = ConnectionSpec.registry[type_name].secrets  # type: ignore[attr-defined]
    binding = connection.bindings.filter(kind=kind).first() or Binding(connection=connection, kind=kind)
    kept = dict(binding.secrets) if binding.type == type_name else {}
    given = {field: values.pop(field) for field in secret_fields if field in values}
    secrets = {**kept, **{field: value for field, value in given.items() if value}}
    try:
        SPEC.validate_python({"type": type_name, **values, **secrets})
    except ValidationError as error:
        first = error.errors()[0]
        field = str(first["loc"][-1]) if first["loc"] else "type"
        raise ApplicationError(f"{field}: {first['msg']}", code="invalid_connection") from error
    binding.type, binding.config, binding.secrets = type_name, values, secrets
    binding.tested_at, binding.test_error = None, ""
    binding.save()
    return binding


def local_root(project: Project, given: str) -> str:
    """A `local` connection stays inside the data folder of its project, or it could read every other one."""
    base = data_folder(project).resolve()
    root = (base / given.strip("/")).resolve() if not given.startswith(str(base)) else Path(given).resolve()
    if not root.is_relative_to(base):
        raise ApplicationError("The folder must stay inside the data folder of the project", code="invalid_path")
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


@transaction.atomic
def connection_delete(*, connection: Connection) -> None:
    connection.delete()


def connection_tested(*, connection: Connection, kind: str, error: str) -> None:
    connection.bindings.filter(kind=kind).update(tested_at=timezone.now(), test_error=error[:500])


@transaction.atomic
def channel_set(*, project: Project, name: str, kind: str, target: str, url: str) -> Channel:
    channel = Channel.objects.filter(project=project, name=name).first() or Channel(project=project, name=name)
    if kind == "email":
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
    try:
        if channel.kind == Channel.Kind.EMAIL:
            send_mail(title, text, None, [channel.target])
        else:
            body = (
                {"text": f"*{title}*\n{text}"}
                if channel.kind == Channel.Kind.SLACK
                else {"title": title, "text": text, **event}
            )
            request = urllib.request.Request(
                channel.secrets["url"], json.dumps(body, default=str).encode(), {"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(request, timeout=10):
                pass
        channel.send_error = ""
    except (OSError, urllib.error.URLError, smtplib.SMTPException) as error:
        logger.warning("channel failed", channel=channel.name, error=str(error))
        channel.send_error = str(error)[:500]
    channel.sent_at = timezone.now()
    channel.save(update_fields=["sent_at", "send_error", "updated_at"])
    return not channel.send_error
