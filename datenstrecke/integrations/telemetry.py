"""The traces of runs, for OpenTelemetry. Only loaded when the operator has named a collector.

Several processes work on a run, some of them days after the others, and all that they share is its id. So the ids of
its trace and of its outer spans follow from that id, and nobody has to pass them on. Workflows know nothing of traces:
Temporal replays them, also with the code of another version, and its sandbox lets them import little.

A span says what ran, how long and how it ended. It never holds the text of an error, which can quote data.
"""

import os
import time
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from functools import cache
from hashlib import blake2b
from importlib.metadata import version
from typing import Any
from uuid import UUID

import structlog
from django.http import HttpRequest
from django.http.response import HttpResponseBase
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.trace import (
    NonRecordingSpan,
    Span,
    SpanContext,
    SpanKind,
    StatusCode,
    TraceFlags,
    Tracer,
    get_current_span,
    set_span_in_context,
)
from opentelemetry.util.types import AttributeValue
from temporalio import client

logger = structlog.get_logger(__name__)

BUILD, REQUEST = "build", "request"
"""The spans whose ids follow from the run: all of it, and the request that has started it."""

CHOSEN: ContextVar[SpanContext | None] = ContextVar("chosen", default=None)
"""The ids of the span that begins now, when they are not random."""
STARTED: ContextVar[list[UUID] | None] = ContextVar("started", default=None)
"""The runs that the current request has started."""


class RunIds(RandomIdGenerator):
    def generate_trace_id(self) -> int:
        chosen = CHOSEN.get()
        return chosen.trace_id if chosen else super().generate_trace_id()

    def generate_span_id(self) -> int:
        chosen = CHOSEN.get()
        return chosen.span_id if chosen else super().generate_span_id()


@cache
def provider() -> TracerProvider:
    """It belongs to datenstrecke alone, so that no library adds spans of its own, such as the text of a prompt.

    It reads the variables of OpenTelemetry. One that makes no sense raises, when the process starts.
    """
    protocol = os.environ.get("OTEL_EXPORTER_OTLP_TRACES_PROTOCOL") or os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL")
    if protocol not in (None, "", "http/protobuf"):
        logger.warning("traces go out as http/protobuf only", asked=protocol)
    resource = Resource.create({"service.version": version("datenstrecke")})
    found = TracerProvider(resource=resource, id_generator=RunIds())
    found.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return found


def tracer() -> Tracer:
    return provider().get_tracer("datenstrecke")


def ids_of(run: UUID, span: str) -> SpanContext:
    """The ids of an outer span of a run, the same in every process. The sampler says whether anybody sees the run."""

    def number(purpose: str, size: int) -> int:
        return int.from_bytes(blake2b(run.bytes, digest_size=size, person=purpose.encode()).digest())

    trace = number("trace", 16)
    sampled = provider().sampler.should_sample(None, trace, BUILD).decision.is_sampled()
    flags = TraceFlags(TraceFlags.SAMPLED if sampled else TraceFlags.DEFAULT)
    return SpanContext(trace, number(span, 8), is_remote=True, trace_flags=flags)


def run_span(run: UUID) -> Span:
    """The span around everything about a run, for what is done inside of it. `span_record` writes it down."""
    return NonRecordingSpan(ids_of(run, BUILD))


def span_record(
    run: UUID,
    span: str,
    *,
    start: int,
    end: int,
    facts: Mapping[str, AttributeValue],
    failed: bool = False,
    kind: SpanKind = SpanKind.INTERNAL,
) -> None:
    """Write an outer span down once it is over. No process sees both ends of a run."""
    chosen = CHOSEN.set(ids_of(run, span))
    try:
        within = Context() if span == BUILD else set_span_in_context(run_span(run))
        made = tracer().start_span(span, within, kind=kind, attributes=facts, start_time=start)
    finally:
        CHOSEN.reset(chosen)
    if failed:
        made.set_status(StatusCode.ERROR)
    made.end(end)


def ids_now() -> dict[str, str]:
    """The ids for a log line, if it is about a run."""
    current, started = get_current_span().get_span_context(), STARTED.get()
    if not current.is_valid:
        if not started:
            return {}
        current = ids_of(started[-1], REQUEST)
    return {"trace_id": f"{current.trace_id:032x}", "span_id": f"{current.span_id:016x}"}


class RequestTracing:
    """The middleware that puts a request into the trace of the run that it has started. Others leave no trace."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response
        provider()

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        begun, started = time.time_ns(), []
        outer = STARTED.set(started)
        try:
            response = self.get_response(request)
        finally:
            STARTED.reset(outer)
        for run in started:
            operation = request.resolver_match.url_name if request.resolver_match else None
            facts = {
                "datenstrecke.run": str(run),
                "datenstrecke.operation": (operation or "other").replace("-", "_"),
                "http.request.method": request.method or "",
                "http.response.status_code": response.status_code,
            }
            failed = response.status_code >= 500
            span_record(run, REQUEST, start=begun, end=time.time_ns(), facts=facts, failed=failed, kind=SpanKind.SERVER)
        return response


class StartTracing(client.Interceptor):
    """Tells the middleware which runs a request has started."""

    def intercept_client(self, next: client.OutboundInterceptor) -> client.OutboundInterceptor:
        class Outbound(client.OutboundInterceptor):
            async def start_workflow(self, input: client.StartWorkflowInput) -> client.WorkflowHandle[Any, Any]:
                handle = await super().start_workflow(input)
                started = STARTED.get()
                if started is not None and input.workflow in ("build", "trigger"):
                    started.append(UUID(input.id.removeprefix("trigger:")))
                return handle

        return Outbound(next)
