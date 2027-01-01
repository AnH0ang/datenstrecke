"""The second step of a sign-in with a password: a code of an authenticator app (RFC 6238), or a recovery code.

`allauth.mfa` does this for the pages of allauth, and also for who comes through a provider. The Studio has pages of
its own, a provider has its own second factor, and several processes answer here, so what was used up and how many
codes were wrong is in the database.
"""

import hmac
import re
import secrets
import time
from base64 import b32decode, b32encode
from collections.abc import MutableMapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil
from typing import Any

import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext_noop as _

from datenstrecke.access.services.audit import audit_record
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.authentication.selectors import second_factor_get
from datenstrecke.authentication.services.notices import owner_tell
from datenstrecke.authentication.services.tokens import token_revoke_all
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User
from datenstrecke.users.services import user_lock, user_password_set

logger = structlog.get_logger(__name__)

PERIOD = 30
"""Seconds, as every authenticator app has it. So are the six digits and SHA-1."""
TRIES, PAUSE, LONGEST = 5, timedelta(minutes=15), timedelta(days=1)
"""After so many wrong codes of the app, nobody can try another one for a while. The pause doubles until a good code
comes, up to the longest."""
DOUBLINGS = 10
"""More of them would not make a pause any longer, and at some point the number is too large for a time."""
RECOVERY_CODES = 10
HALF, HALF_LASTS = "half_signed_in", 10 * 60
"""Where a session keeps whose password was right, and for how many seconds."""


def code_at(*, key: str, step: int) -> str:
    digest = hmac.digest(b32decode(key), step.to_bytes(8), "sha1")
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start : start + 4]) & 0x7FFF_FFFF) % 1_000_000:06}"


def step_find(*, factor: SecondFactor, code: str) -> int | None:
    """The half minute that a code belongs to. A clock may be off by one of them."""
    now = int(time.time()) // PERIOD
    try:
        for step in (now - 1, now, now + 1):
            if step > factor.last_step and constant_time_compare(code_at(key=factor.key, step=step), code):
                return step
    except ValueError:
        # The key was encrypted with a secret key that the server no longer has.
        logger.warning("second factor cannot be read", user=str(factor.user.id))
    return None


def recovery_digest(code: str) -> str:
    return salted_hmac("datenstrecke.recovery", code, algorithm="sha256").hexdigest()


@transaction.atomic
def second_factor_begin(*, user: User) -> SecondFactor:
    """Make a key for an authenticator app. It counts once `second_factor_confirm` has seen a code."""
    user = user_lock(user=user)
    if not settings.DATENSTRECKE_PASSWORD_SIGN_IN or not user.has_usable_password():
        raise ApplicationError(_("You sign in without a password"), code="no_password")
    if second_factor_get(user=user):
        raise ApplicationError(_("You have a second factor already. Turn it off first"), code="second_factor_on")
    values = {"key": b32encode(secrets.token_bytes(20)).decode()}
    return SecondFactor.objects.update_or_create(user=user, defaults=values)[0]


@transaction.atomic
def second_factor_confirm(
    *, user: User, password: str, code: str, revoke_tokens: bool = False
) -> tuple[User, list[str]]:
    """Ask for a code at every sign-in from now on. Returns the account as it is now, for the session that goes on, and
    the recovery codes, which nobody can see again. Tokens go on working without a code, unless they are revoked."""
    user = user_lock(user=user)
    if not user.check_password(password):
        raise ApplicationError(_("The password is wrong"), code="wrong_credentials")
    factor = SecondFactor.objects.filter(user=user, confirmed_at=None).first()
    step = factor and step_find(factor=factor, code=re.sub(r"\s", "", code))
    if not factor or not step:
        raise ApplicationError(_("This code is wrong. Check the clock of your phone"), code="wrong_code")
    codes = [secrets.token_hex(6) for _ in range(RECOVERY_CODES)]
    factor.confirmed_at, factor.last_step = timezone.now(), step
    factor.recovery_codes = [recovery_digest(code) for code in codes]
    factor.full_clean()
    factor.save()
    # The same password, hashed anew, ends the sessions that began without a code.
    user_password_set(user=user, password=password)
    if revoke_tokens:
        token_revoke_all(user=user)
    owner_tell(user=user, what="A second factor was turned on")
    logger.info("second factor turned on", user=str(user.id))
    return user, [f"{code[:6]}-{code[6:]}" for code in codes]


@dataclass(frozen=True)
class Verdict:
    """What came of a code."""

    problem: str = ""
    """What is wrong with it, or nothing."""
    until: datetime | None = None
    """When the pause ends, if there is one. It may have begun with this code."""
    wrong_before: int = 0
    """How many wrong codes there were since the last good one, if they were enough for a pause."""


@transaction.atomic
def code_count(*, user: User, recovery: bool) -> Verdict:
    """Count a code of the app as a wrong one, before anybody looks at it. So no try is free: where the count fails, a
    good code does not get in either."""
    factor = SecondFactor.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
    if factor is None:
        return Verdict("second_factor_off")
    wrong_before = factor.pauses and factor.pauses * TRIES + factor.failures
    if recovery:
        return Verdict(wrong_before=wrong_before)
    if factor.blocked_until and factor.blocked_until > timezone.now():
        return Verdict("too_many_codes", until=factor.blocked_until)
    factor.failures += 1
    until = None
    if factor.failures >= TRIES:
        until = timezone.now() + min(PAUSE * 2 ** min(factor.pauses, DOUBLINGS), LONGEST)
        factor.failures, factor.pauses, factor.blocked_until = 0, factor.pauses + 1, until
    factor.save()
    return Verdict(until=until, wrong_before=wrong_before)


@transaction.atomic
def code_accept(*, user: User, code: str) -> bool:
    """Whether a code is good. Then it is used up, and what `code_count` has counted is forgotten."""
    factor = SecondFactor.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
    if factor is None:
        return False
    if (digest := recovery_digest(code)) in factor.recovery_codes:
        factor.recovery_codes.remove(digest)
    elif step := step_find(factor=factor, code=code):
        factor.last_step = step
    else:
        return False
    factor.failures, factor.pauses, factor.blocked_until = 0, 0, None
    factor.save()
    return True


def code_use(*, user: User, code: str) -> Verdict:
    """Take a code. A good one is used up, and a wrong one stays counted.

    A recovery code also works during a pause. Otherwise whoever knows the password could keep the owner out for good.
    It is too long to be guessed, and `RecoveryThrottle` limits the tries of each client.
    """
    given = re.sub(r"[\s-]", "", code).lower()
    recovery = not re.fullmatch(r"\d{6}", given)
    counted = code_count(user=user, recovery=recovery)
    if counted.problem:
        return counted
    if code_accept(user=user, code=given):
        return Verdict(wrong_before=counted.wrong_before)
    logger.warning("wrong recovery code" if recovery else "wrong code", user=str(user.id))
    if counted.until:
        target = f"{TRIES} wrong codes, blocked until {counted.until:%Y-%m-%d %H:%M} UTC"
        audit_record(actor=user, operation="second_factor_block", outcome="denied", target=target)
    return Verdict("wrong_code")


def second_factor_check(*, user: User, code: str) -> int:
    """Raises unless the code is good. That comes after the commit, so that a wrong code stays counted.

    Returns how many wrong codes somebody has entered before, if there were enough of them to worry about.
    """
    verdict = code_use(user=user, code=code)
    if not verdict.problem:
        return verdict.wrong_before
    minutes = ceil((verdict.until - timezone.now()).total_seconds() / 60) if verdict.until else 0
    texts = {
        "wrong_code": _("This code is wrong, or it was used before"),
        "too_many_codes": _("Too many wrong codes. Wait {minutes} minutes, or enter a recovery code")
        if minutes < 120
        else _("Too many wrong codes. Wait {hours} hours, or enter a recovery code"),
        "second_factor_off": _("Your account has no second factor"),
    }
    values = {"minutes": minutes, "hours": ceil(minutes / 60)}
    raise ApplicationError(texts[verdict.problem], code=verdict.problem, values=values)


def second_factor_remove(*, user: User) -> None:
    """The password alone is enough again. Who may ask for that is for the caller to check."""
    SecondFactor.objects.filter(user=user).delete()
    owner_tell(user=user, what="Your second factor was turned off")
    logger.info("second factor turned off", user=str(user.id))


def second_factor_take(*, user: User, actor: User) -> None:
    """Take it away from somebody who has lost it."""
    if user == actor:
        # Otherwise a session that somebody has left open would be enough.
        raise ApplicationError(_("Turn your own one off on the Account page, with a code"), code="own_second_factor")
    second_factor_remove(user=user)


def sign_in_halve(*, session: MutableMapping[str, Any], user: User) -> None:
    """Remember that the password was right. Nobody is signed in by that."""
    session[HALF] = {"user": str(user.id), "hash": user.get_session_auth_hash(), "at": int(time.time())}


def sign_in_complete(*, session: MutableMapping[str, Any], code: str) -> tuple[User, int]:
    """Who may sign in now, after the password and with a code, and how many wrong codes there were before."""
    half = session.get(HALF) or {"user": None, "hash": "", "at": 0}
    user = User.objects.filter(id=half["user"], is_active=True).first()
    # The password can have changed since then.
    known = user and constant_time_compare(half["hash"], user.get_session_auth_hash())
    if not user or not known or half["at"] < time.time() - HALF_LASTS or not second_factor_get(user=user):
        raise ApplicationError(_("This took too long. Start again with your password"), code="start_again")
    wrong_before = second_factor_check(user=user, code=code)
    del session[HALF]
    return user, wrong_before
