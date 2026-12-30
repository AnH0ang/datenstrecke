"""How a stranger makes an account: the address first, and everything else with the link that comes to it.

So there is no account before somebody has shown that the address is theirs, and nobody can wait with a password of
their own at the address of a colleague.
"""

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext
from django.utils.translation import gettext_noop as _

from datenstrecke.authentication.selectors import sign_up_open
from datenstrecke.authentication.services.accounts import account_welcome
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.mail import mail_later, mail_send
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create, user_name_set, user_password_set

SALT = "datenstrecke.sign-up"


def sign_up_begin(*, email: str) -> None:
    """Send a link to an address, with which its owner makes an account.

    Nobody else may learn whether there is one already. So the answer does not wait for the search, and is always the
    same.
    """
    if not sign_up_open():
        raise ApplicationError(
            _("Nobody can sign up here. Ask an administrator for an invitation"), code="sign_up_closed"
        )
    language = translation.get_language() or settings.LANGUAGE_CODE
    mail_later(sign_up_link_send, email=email_normalize(email), language=language)


def sign_up_link_send(*, email: str, language: str) -> None:
    """In the language of whoever has asked for the link, which most likely is the reader."""
    known = User.objects.filter(email=email, kind=User.Kind.PERSON).first()
    if known and not known.is_active:
        return
    studio = settings.STUDIO_URL
    with translation.override(language):
        if known and not known.pending:
            mail_send(
                to=email,
                subject=gettext("You have an account at datenstrecke already"),
                text=gettext("Somebody wanted to sign up with this address at {studio}, but it has an account.").format(
                    studio=studio
                ),
                button=gettext("Sign in"),
                link=f"{studio}/sign-in",
                note=gettext(
                    "If you forgot your password, choose a new one at {address}. "
                    "If that was not you, ignore this message."
                ).format(address=f"{studio}/forgot-password"),
                language=language,
            )
            return
        mail_send(
            to=email,
            subject=gettext("Confirm your e-mail address for datenstrecke"),
            text=gettext("You are almost done. Confirm your address to create your account at {studio}.").format(
                studio=studio
            ),
            button=gettext("Confirm your address"),
            # What is behind a # stays in the browser, so no log and no other site ever gets the secret.
            link=f"{studio}/sign-up/confirm#{signing.dumps(email, salt=SALT)}",
            note=gettext(
                "The link works once, for {hours} hours. "
                "If you did not sign up, ignore this message. There is no account without the link."
            ).format(hours=settings.SIGN_UP_TIMEOUT // 3600),
            language=language,
        )


def sign_up_read(*, secret: str) -> str:
    """The address that a link has come to. It is signed and nowhere stored, and ends with the account that it makes."""
    if not sign_up_open():
        raise ApplicationError(
            _("Nobody can sign up here. Ask an administrator for an invitation"), code="sign_up_closed"
        )
    try:
        email = signing.loads(secret, salt=SALT, max_age=settings.SIGN_UP_TIMEOUT)
    except signing.BadSignature:
        email = ""
    known = User.objects.filter(username=email).first()
    if not email or (known and not known.pending):
        raise ApplicationError(_("This link does not work any more. Sign in, or ask for a new one"), code="dead_link")
    return email


@transaction.atomic
def account_create(*, secret: str, name: str, password: str) -> User:
    """Make the account that a link is for. It sees no project of others until somebody gives it a role.

    Somebody can have given it one before, by the address. Then the account is there and waits for its owner, who has
    just shown who they are.
    """
    email = sign_up_read(secret=secret)
    # Of two requests with the same link, the second one waits here, and then finds an account that waits no more.
    added = User.objects.select_for_update().filter(username=email).first()
    user = added or user_create(email=email)
    if not user.pending:
        raise ApplicationError(_("This link does not work any more. Sign in, or ask for a new one"), code="dead_link")
    user_name_set(user=user, name=name)
    validate_password(password, user=user)
    user.save(update_fields=["first_name", "last_name"])
    user_password_set(user=user, password=password)
    # So that a provider that has checked the address as well opens this account, and takes nothing away from it.
    EmailAddress.objects.bulk_create(
        [EmailAddress(user=user, email=email, verified=True, primary=True)], ignore_conflicts=True
    )
    if added is None:
        account_welcome(user=user)
    return user
