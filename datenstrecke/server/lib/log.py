"""One format for every line that the server logs: text in development, one JSON object per line in production.

Modules log through `structlog.get_logger(__name__)`. The engine stays with the standard library, because it runs in
the environment of a project, which has no structlog.
"""

import logging.config

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger


def request_drop(logger: WrappedLogger, name: str, event: EventDict) -> EventDict:
    """Some libraries attach a whole request to a record."""
    event.pop("request", None)
    return event


SHARED: list[Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_logger_name,
    structlog.stdlib.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.StackInfoRenderer(),
]
# Libraries that bring handlers of their own. Their records go to the root like all others.
ROOTED = {"handlers": [], "level": "INFO", "propagate": True}


def logging_setup(*, debug: bool) -> None:
    # Tracebacks never show local variables, which can hold the secrets of a connection.
    render: list[Processor] = (
        [structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)]
        if debug
        else [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
    )
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *SHARED,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "structlog": {
                    "()": structlog.stdlib.ProcessorFormatter,
                    "foreign_pre_chain": [*SHARED, structlog.stdlib.ExtraAdder(), request_drop],
                    "processors": [structlog.stdlib.ProcessorFormatter.remove_processors_meta, *render],
                }
            },
            "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "structlog"}},
            "root": {"handlers": ["console"], "level": "INFO"},
            "loggers": {
                "_granian": ROOTED,
                "granian.access": ROOTED,
                "alembic": {"level": "WARNING"},
                "httpx": {"level": "WARNING"},
                "temporalio": {"level": "WARNING"},
            },
        }
    )
