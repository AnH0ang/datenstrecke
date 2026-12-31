"""Turnstile, the captcha of Cloudflare: https://developers.cloudflare.com/turnstile/"""

import httpx
import structlog
from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError

logger = structlog.get_logger(__name__)

VERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def captcha_ready() -> bool:
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


def captcha_check(*, answer: str) -> None:
    """Refuse a request that no person has made. Every answer counts once, and Cloudflare remembers that.

    If Cloudflare is away, nobody gets through. Otherwise it would be enough to keep it busy.
    """
    if not captcha_ready():
        return
    try:
        found = httpx.post(
            VERIFY, data={"secret": settings.TURNSTILE_SECRET_KEY, "response": answer}, timeout=10
        ).json()
    except (httpx.HTTPError, ValueError) as error:
        logger.error("the captcha could not be checked", error=str(error))
        raise ApplicationError(
            _("The check that you are a person does not answer. Try again in a moment"), code="captcha_offline"
        ) from error
    if not found.get("success"):
        logger.info("captcha refused", reasons=found.get("error-codes"))
        raise ApplicationError(_("Show once more that you are a person"), code="captcha")
