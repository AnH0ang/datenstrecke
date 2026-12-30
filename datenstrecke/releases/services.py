"""Looks once a day whether there is a newer release. GitHub learns no more than from any other request."""

import re
from datetime import timedelta

import httpx
import structlog
from django.conf import settings
from django.utils import timezone
from django.utils.crypto import salted_hmac

from datenstrecke.integrations import temporal
from datenstrecke.releases.models import Release

logger = structlog.get_logger(__name__)

NEWEST = "https://api.github.com/repos/AnH0ang/datenstrecke/releases/latest"


def release_schedule() -> None:
    if not settings.DATENSTRECKE_RELEASE_CHECK:
        temporal.schedule_delete("release")
        return
    # Each installation has a time of its own, which stays the same, so that not all of them ask at midnight.
    minute = int(salted_hmac("datenstrecke.release", "", algorithm="sha256").hexdigest(), 16) % (24 * 60)
    cron = f"{minute % 60} {minute // 60} * * *"
    temporal.schedule_set("release", workflow="release", args=[], cron=cron, pool=temporal.INTERACTIVE)


def release_check() -> None:
    """Without a network, or with an answer that makes no sense, everything stays as it is."""
    known = Release.objects.first() or Release()
    # Temporal makes up for the times that it has missed, all at once.
    asked = known.updated_at and known.updated_at > timezone.now() - timedelta(hours=23)
    if asked or not settings.DATENSTRECKE_RELEASE_CHECK:
        return
    try:
        # Without a name of its own, the request would say which version of the library sends it.
        answer = httpx.get(NEWEST, headers={"User-Agent": "datenstrecke"}, timeout=10)
        found = re.fullmatch(r"v(\d+\.\d+\.\d+)", answer.raise_for_status().json()["tag_name"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        logger.info("the newest release is unknown", error=str(error))
        return
    if found:
        known.version = found[1]
        known.full_clean()
        known.save()
