"""The errors of the API and the workers, for Sentry. Only loaded when the operator has set a DSN.

An event says what failed and where: the error with its traceback, and the request, or the activity and the run. By
default, the SDK also sends who asked, the body of the request, the variables of each function, which can hold the
secrets of a connection, and the addresses of other servers, which are secret for a webhook. None of that leaves here.
"""

import re

import sentry_sdk
from django.conf import settings
from sentry_sdk.integrations.atexit import AtexitIntegration
from sentry_sdk.integrations.dedupe import DedupeIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.excepthook import ExcepthookIntegration
from sentry_sdk.integrations.threading import ThreadingIntegration
from sentry_sdk.types import Event, Hint
from structlog.typing import EventDict, WrappedLogger

from datenstrecke.core.exceptions import ApplicationError


def request_shorten(event: Event, hint: Hint) -> Event:
    """A request keeps its method and its address, without the secret that the one of a webhook ends with."""
    if request := event.get("request"):
        address = re.sub(r"(/webhooks/[^/]+/).+", r"\1…", str(request.get("url", "")))
        event["request"] = {"method": request.get("method", ""), "url": address}
    return event


def reporting_start() -> None:
    # Logging is set up before the apps are, and needs this module.
    from datenstrecke.integrations.runtime import InfrastructureError

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.SENTRY_ENVIRONMENT,
        release=settings.SENTRY_RELEASE,
        # A project has these, and not the server. Its people see them on the page of the run. They can quote data.
        ignore_errors=[ApplicationError, InfrastructureError],
        before_send=request_shorten,
        data_collection={"user_info": False, "http_bodies": [], "stack_frame_variables": False},
        max_breadcrumbs=0,
        auto_session_tracking=False,
        # Only these. Others would add trace headers to requests to other servers, and watch every library.
        default_integrations=False,
        integrations=[
            AtexitIntegration(),
            DedupeIntegration(),
            DjangoIntegration(),
            ExcepthookIntegration(),
            ThreadingIntegration(),
        ],
    )


def error_report(logger: WrappedLogger, name: str, event: EventDict) -> EventDict:
    """Report the line of an error. What an activity or a workflow raises, Temporal logs as a warning."""
    error = event.get("exc_info")
    if event["level"] in ("error", "critical") or (error and event["logger"].startswith("temporalio.")):
        fields = {key: value for key, value in event.items() if key[0] != "_" and key != "exc_info"}
        with sentry_sdk.new_scope() as scope:
            scope.set_context("log", fields)
            if error:
                scope.capture_exception(None if error is True else error)
            else:
                scope.capture_message(event["event"], "error")
    return event
