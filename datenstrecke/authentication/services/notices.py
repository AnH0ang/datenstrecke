"""What the owner of an account hears about it, also when somebody else is the one who has changed it."""

from functools import partial

from django.conf import settings
from django.db import transaction

from datenstrecke.integrations.mail import mail_later, mail_ready, mail_send
from datenstrecke.users.models import User


def owner_tell(*, user: User, what: str) -> None:
    """Write to the owner that something about signing in has changed. The mail follows the commit, and nobody waits
    for it."""
    if not mail_ready():
        return
    text = (
        f"{what}. This is about your account at {settings.STUDIO_URL}.\n\n"
        "If that was not you, tell an administrator, and choose a new password."
    )
    link = f"{settings.STUDIO_URL}/forgot-password"
    mail = partial(mail_later, mail_send, to=user.email, subject=what, text=text, button="New password", link=link)
    transaction.on_commit(mail)
