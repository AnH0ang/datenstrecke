"""The way of a sign-in from the browser to the desktop app. Providers such as Google refuse the windows of other
programs, so people sign in with their browser, and the app gets a code from there."""

import base64
import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.authentication.models import SignInCode
from datenstrecke.authentication.services.tokens import token_digest
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User

LIFETIME = timedelta(minutes=1)


@transaction.atomic
def sign_in_code_create(*, user: User, challenge: str) -> str:
    """The code, which is stored as a hash. It takes the place of those from before, also of the ones that nobody has
    used."""
    SignInCode.objects.filter(user=user).delete()
    secret = secrets.token_urlsafe(32)
    code = SignInCode(user=user, digest=token_digest(secret), challenge=challenge, expires_at=timezone.now() + LIFETIME)
    code.full_clean()
    code.save()
    return secret


def sign_in_code_redeem(*, code: str, verifier: str) -> User:
    """Whom a code signs in. Every try uses it up, also a wrong one, so the code is gone before anything is checked."""
    with transaction.atomic():
        # Two requests can come with the same code at once. The second one waits here, and then finds nothing.
        found = SignInCode.objects.select_for_update().filter(digest=token_digest(code)).first()
        if found:
            found.delete()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    if (
        not found
        or found.expires_at <= timezone.now()
        or not secrets.compare_digest(found.challenge, challenge)
        or not found.user.is_active
    ):
        raise ApplicationError(_("This sign-in does not work any more. Start again in the app"), code="dead_code")
    return found.user
