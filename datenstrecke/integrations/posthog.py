"""Usage data and errors for PostHog, about people who have agreed. Only if the operator has named a project there.

An event says which operation somebody has used and how it ended. It never names a project or anything in one. An error
says where it happened and what kind it is, but not its text, which can quote data.
"""

from functools import cache
from importlib.metadata import version
from typing import TYPE_CHECKING, Any

from django.conf import settings

from datenstrecke.users.models import User

if TYPE_CHECKING:
    from posthog import Posthog


@cache
def client() -> "Posthog":
    """It sends from a thread of its own, and what goes wrong there or in a call never reaches the caller."""
    from posthog import Posthog

    return Posthog(
        settings.POSTHOG_TOKEN,
        host=settings.POSTHOG_HOST,
        before_send=text_drop,
        super_properties={"version": version("datenstrecke")},
    )


def text_drop(event: dict[str, Any]) -> dict[str, Any]:
    """Take out the text of an error, and of every error that has led to it."""
    for error in event["properties"].get("$exception_list", []):
        error["value"] = error["type"]
    return event


def agreed(user: Any) -> bool:
    return bool(settings.POSTHOG_TOKEN) and isinstance(user, User) and user.usage_allowed is True


def usage_record(*, user: Any, event: str, **facts: str | float) -> None:
    """Say that somebody has done something. `facts` hold no names that people have chosen."""
    if agreed(user):
        client().capture(event, distinct_id=str(user.id), properties=facts)


def error_record(*, user: Any, error: BaseException, operation: str) -> None:
    if agreed(user):
        client().capture_exception(error, distinct_id=str(user.id), properties={"operation": operation})
