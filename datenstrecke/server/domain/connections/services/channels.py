import smtplib
import ssl
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.connections.schemas import ChannelInput
from datenstrecke.server.domain.connections.services.connections import name_check
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService
from datenstrecke.server.settings import settings_get

logger = structlog.get_logger(__name__)


class ChannelService(BaseService[m.Channel], model=m.Channel):
    """Where notifications go."""

    async def of_project(self, project: m.Project, names: list[str] | None = None) -> list[m.Channel]:
        found = select(m.Channel).where(m.Channel.project_id == project.id).order_by(m.Channel.name)
        if names is not None:
            found = found.where(m.Channel.name.in_(names))
        return list(await self.session.scalars(found))

    async def define(self, project: m.Project, name: str, data: ChannelInput) -> m.Channel:
        channel = await self.get_one_or_none(project_id=project.id, name=name) or m.Channel(
            project_id=project.id, name=name_check(name), secrets={}
        )
        if data.kind == "email":
            if "@" not in data.target:
                raise ApplicationError("Give an e-mail address", code="invalid_channel")
            channel.target, channel.secrets = data.target, {}
        else:
            address = data.url or channel.secrets.get("url", "")
            parts = urlsplit(address)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ApplicationError("Give the address of the webhook", code="invalid_channel")
            # The address of a webhook is its password, so only the host is shown.
            channel.target, channel.secrets = parts.hostname, {"url": address}
        channel.kind = data.kind
        return await self.save(channel)

    async def remove(self, channel: m.Channel) -> None:
        await self.session.delete(channel)
        await self.session.flush()

    async def send(self, channel: m.Channel, *, title: str, text: str, event: dict[str, Any]) -> bool:
        """Send one message. A failure is recorded on the channel and never fails a run."""
        failure = ""
        try:
            if channel.kind == "email":
                await sync_to_thread(mail_send, channel.target, title, text)
            else:
                await webhook_send(channel, title, text, event)
        except (OSError, httpx.HTTPError, httpx.InvalidURL) as error:
            # The errors of `smtplib` are an `OSError` too.
            logger.warning("channel failed", channel=channel.name, error=str(error))
            failure = str(error)[:500]
        channel.sent_at, channel.send_error = now(), failure
        await self.save(channel)
        return not failure


def http_open() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=10, follow_redirects=True)


async def webhook_send(channel: m.Channel, title: str, text: str, event: dict[str, Any]) -> None:
    slack = channel.kind == "slack"
    body = {"text": f"*{title}*\n{text}"} if slack else {"title": title, "text": text, **event}
    async with http_open() as http:
        response = await http.post(channel.secrets["url"], json=body)
    if response.is_error:
        # `raise_for_status` would put the address into the message, and the address is a secret.
        raise OSError(f"The channel answered {response.status_code} {response.reason_phrase}")


def mail_send(address: str, title: str, text: str) -> None:
    """Through the mail server that an administrator has set up."""
    mail = settings_get().mail
    if not mail.host:
        raise OSError("No mail server is set up. An administrator can set SMTP_HOST")
    message, context = EmailMessage(), ssl.create_default_context()
    message["From"], message["To"], message["Subject"] = mail.sender, address, title
    message.set_content(text)
    with (
        smtplib.SMTP_SSL(mail.host, mail.port, timeout=10, context=context)
        if mail.security == "tls"
        else smtplib.SMTP(mail.host, mail.port, timeout=10)
    ) as server:
        if mail.security == "starttls":
            server.starttls(context=context)
        if mail.user:
            server.login(mail.user, mail.password)
        server.send_message(message)
