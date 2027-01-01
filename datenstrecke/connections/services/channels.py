from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from anymail.exceptions import AnymailError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.connections.channels import KINDS, Message
from datenstrecke.connections.models import Channel
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.outgoing import address_check
from datenstrecke.projects.models import Project

logger = structlog.get_logger(__name__)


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
        KINDS[channel.kind].send(target=channel.target, url=channel.secrets.get("url", ""), message=message)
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
