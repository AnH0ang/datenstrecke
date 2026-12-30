"""Messages to one person about their account. Messages about a project go through its channels."""

import hashlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import structlog
from anymail.exceptions import AnymailError
from django.conf import settings
from django.core.cache import cache
from django.core.mail import mailers, send_mail
from django.db import connection
from django.template.loader import render_to_string
from django.utils import translation

logger = structlog.get_logger(__name__)

PER_HOUR = 10
"""Messages about roles to one address."""

LATER = ThreadPoolExecutor(2, thread_name_prefix="mail")
"""It starts its threads with the first message. Before the process ends, it sends what still waits."""


def mail_ready() -> bool:
    """Whether a link can reach somebody: there is a way to send mail, and the installation knows its own address."""
    return "default" in mailers and bool(settings.STUDIO_URL)


def mail_allowed(*, to: str) -> bool:
    """Whether one more message about a role may go to an address. Somebody could fill the mailbox of a stranger with
    them. Each process of the API counts for itself."""
    key = f"mail:{hashlib.sha256(to.encode()).hexdigest()}"
    cache.add(key, 0, timeout=60 * 60)
    allowed = cache.incr(key) <= PER_HOUR
    if not allowed:
        logger.warning("too many mails to one address")
    return allowed


def mail_send(
    *, to: str, subject: str, text: str, button: str = "", link: str = "", note: str = "", language: str = "en"
) -> bool:
    """Whether the mail server or the provider took the message. A failure is logged and never raised.

    `button` says what the `link` is for, and `note` stands below both of them. `language` is the one of these texts,
    for the words of the template around them. It is not the one of the request, because most mails go to somebody else.
    """
    # A name in the subject can hold a line break, which would start another header.
    subject = " ".join(subject.split())
    values = {"subject": subject, "text": text, "button": button, "link": link, "note": note}
    plain = "\n\n".join(part for part in (text, link and f"{button}:\n{link}", note) if part)
    with translation.override(language):
        page = render_to_string("integrations/mail.html", values)
    try:
        send_mail(subject, plain, None, [to], html_message=page)
    except (AnymailError, OSError, ValueError) as error:
        # The errors of `smtplib` are an `OSError` too, and an address that no mail can go to is a `ValueError`. Some
        # quote the address.
        logger.warning("mail failed", error=str(error).replace(to, "…"))
        return False
    return True


def mail_later(write: Callable[..., Any], **values: Any) -> None:
    """Call something that sends mail, without the request waiting for it."""

    def call() -> None:
        try:
            write(**values)
        except Exception:
            logger.exception("mail failed")
        finally:
            connection.close()

    LATER.submit(call)
