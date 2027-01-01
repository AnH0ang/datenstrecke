"""How a person gets another password: with the one from before, or with a link that comes by mail."""

from uuid import UUID

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext
from django.utils.translation import gettext_noop as _

from datenstrecke.access.services.audit import audit_record
from datenstrecke.authentication.services.notices import owner_tell
from datenstrecke.authentication.services.tokens import token_revoke_all
from datenstrecke.common.services import model_update
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.mail import mail_later, mail_ready, mail_send
from datenstrecke.users.models import User
from datenstrecke.users.services import user_lock, user_password_choose


@transaction.atomic
def password_change(*, user: User, current: str, password: str) -> User:
    """Sessions belong to the password that they began with, so all of them end. Returns the account as it is now."""
    user = user_lock(user=user)
    if not settings.DATENSTRECKE_PASSWORD_SIGN_IN or not user.has_usable_password():
        raise ApplicationError(_("You sign in without a password"), code="no_password")
    if not user.check_password(current):
        raise ApplicationError(_("The current password is wrong"), code="wrong_credentials")
    owner_tell(user=user, what="Your password was changed")
    return user_password_choose(user=user, password=password)


def password_forget(*, email: str) -> None:
    """Send a link for a new password to an address, if there is an account with a password for it.

    Nobody else may learn whether there is one. So the answer does not wait for the search, and is always the same.
    """
    if not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
        raise ApplicationError(_("Sign in through the identity provider"), code="password_disabled")
    if not mail_ready():
        raise ApplicationError(_("This installation sends no e-mail. Ask an administrator"), code="no_mail")
    language = translation.get_language() or settings.LANGUAGE_CODE
    mail_later(password_link_send, email=email, language=language)


def link_owner(user: User) -> User:
    """Whom Django's token is made for. It ends with any change to the account that it gets.

    For the account itself, that would be the next sign-in and the next password as well. Whoever knows the password
    could then end each link before its owner has used it. So a link only ends with time, and with the next reset.
    """
    return User(id=user.id, email=user.email, password=f"reset {user.password_reset_at}")


def password_link_send(*, email: str, language: str) -> None:
    """In the language of whoever has asked for the link, which most likely is the reader."""
    user = User.objects.filter(email=email_normalize(email), kind=User.Kind.PERSON, is_active=True).first()
    if user is None or not user.has_usable_password():
        return
    studio = settings.STUDIO_URL
    with translation.override(language):
        mail_send(
            to=user.email,
            subject=gettext("Choose a new password for datenstrecke"),
            text=gettext("Somebody asked for a new password for your account at {studio}.").format(studio=studio),
            button=gettext("Choose a new password"),
            # What is behind a # stays in the browser, so no log and no other site ever gets the secret.
            link=f"{studio}/new-password#{user.id}.{default_token_generator.make_token(link_owner(user))}",
            note=gettext(
                "The link works once, for {minutes} minutes. "
                "If you did not ask for it, ignore this message. Your password stays as it is."
            ).format(minutes=settings.PASSWORD_RESET_TIMEOUT // 60),
            language=language,
        )


@transaction.atomic
def password_reset(*, secret: str, password: str, revoke_tokens: bool = False) -> User:
    """Set the password that a link is for. It ends every session and begins none, so a second factor still counts.

    Tokens outlive a password. Whoever fears that somebody else has one can revoke all of their own with it.
    """
    account, _dot, token = secret.partition(".")
    try:
        # A second request with the same link waits here, and then finds another password.
        user = User.objects.select_for_update().filter(id=UUID(account), is_active=True).first()
    except ValueError:
        user = None
    alive = user and user.has_usable_password() and default_token_generator.check_token(link_owner(user), token)
    if user is None or not alive or not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
        raise ApplicationError(_("This link does not work any more. Ask for a new one"), code="dead_link")
    user_password_choose(user=user, password=password)
    model_update(instance=user, fields=["password_reset_at"], data={"password_reset_at": timezone.now()})
    if revoke_tokens:
        token_revoke_all(user=user)
    owner_tell(user=user, what="Your password was changed")
    audit_record(actor=user, operation="password_reset", target="with every token" if revoke_tokens else "")
    return user
