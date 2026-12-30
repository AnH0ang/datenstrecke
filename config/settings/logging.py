"""One format for every line that the server logs: text in development, one JSON object per line in production.

Modules log through `structlog.get_logger(__name__)`. The engine stays with the standard library, because it runs in
the environment of a project, which has no structlog.
"""

import re

import structlog
from structlog.typing import EventDict, WrappedLogger

from config.env import env
from config.settings.sentry import SENTRY_DSN
from config.settings.tracing import OPENTELEMETRY


def request_drop(logger: WrappedLogger, name: str, event: EventDict) -> EventDict:
    """Django attaches the request, or its socket, and a second time to its records."""
    event.pop("request", None)
    event.pop("server_time", None)
    return event


def webhook_hide(logger: WrappedLogger, name: str, event: EventDict) -> EventDict:
    """The address of a webhook ends with its secret, and Django logs the address of every request that it refuses."""
    if isinstance(event.get("event"), str):
        event["event"] = re.sub(r"(/api/v1/webhooks/[^/\s]+/)[^\s\"?]+", r"\1…", event["event"])
    return event


def trace_add(logger: WrappedLogger, name: str, event: EventDict) -> EventDict:
    """The ids of the trace that a line about a run belongs to, so that one leads to the other."""
    from datenstrecke.integrations.telemetry import ids_now

    return {**event, **ids_now()}


SHARED = [
    structlog.contextvars.merge_contextvars,
    *([trace_add] if OPENTELEMETRY else []),
    structlog.stdlib.add_logger_name,
    structlog.stdlib.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.StackInfoRenderer(),
]
REPORT = []
if SENTRY_DSN:
    # Here and not in a processor, because workflows log too, and their sandbox would load the module once more.
    from datenstrecke.integrations.reporting import error_report

    REPORT = [error_report]
# Tracebacks never show local variables, which can hold the secrets of a connection.
RENDER = (
    [structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)]
    if env.bool("DJANGO_DEBUG", default=False)
    else [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
)
# Libraries that bring handlers of their own. Their records go to the root like all others.
ROOTED = {"handlers": [], "level": "INFO", "propagate": True}

structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        *SHARED,
        *REPORT,
        structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structlog": {
            "()": structlog.stdlib.ProcessorFormatter,
            "foreign_pre_chain": [*SHARED, structlog.stdlib.ExtraAdder(), request_drop, webhook_hide, *REPORT],
            "processors": [structlog.stdlib.ProcessorFormatter.remove_processors_meta, *RENDER],
        }
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "structlog"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": ROOTED,
        "django.server": ROOTED,
        "_granian": ROOTED,
        "granian.access": ROOTED,
        "httpx": {"level": "WARNING"},
        "temporalio": {"level": "WARNING"},
    },
}
