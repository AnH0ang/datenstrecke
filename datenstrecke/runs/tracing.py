"""What a worker writes into the trace of a run, around its activities. See `integrations/telemetry.py`."""

import inspect
from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
from opentelemetry.trace import Span, StatusCode, use_span
from opentelemetry.util.types import AttributeValue
from temporalio import activity
from temporalio.exceptions import is_cancelled_exception
from temporalio.worker import ActivityInboundInterceptor, ExecuteActivityInput, Interceptor

from datenstrecke.integrations.telemetry import BUILD, provider, run_span, span_record, tracer
from datenstrecke.projects.models import PROD
from datenstrecke.runs.models import NodeExecution, Run

logger = structlog.get_logger(__name__)

Facts = dict[str, AttributeValue]


def build_facts(run: Run) -> Facts:
    return {
        "datenstrecke.run": str(run.id),
        "datenstrecke.project": run.project.slug,
        # Branches can have the name of a person.
        "datenstrecke.environment": PROD if run.environment == PROD else "dev",
        **({"datenstrecke.trigger": run.trigger} if run.trigger else {}),
        "datenstrecke.outcome": run.status,
    }


def plan_facts(run: Run) -> Facts:
    status = NodeExecution.Status
    return {
        "datenstrecke.steps": run.nodes.count(),
        "datenstrecke.steps_to_run": run.nodes.filter(status=status.QUEUED).count(),
        "datenstrecke.outcome": "failed" if run.error else "planned",
    }


def step_facts(run: Run, node: str) -> Facts:
    step = run.nodes.get(node=node)
    return {
        "datenstrecke.step": step.node,
        "datenstrecke.step.type": step.type,
        "datenstrecke.step.action": step.action,
        "datenstrecke.step.attempt": step.attempts,
        "datenstrecke.pool": activity.info().task_queue,
        "datenstrecke.outcome": step.status,
    }


def nanoseconds(at: datetime) -> int:
    return int(at.timestamp() * 1_000_000) * 1_000


def part_describe(span: Span, *, run_id: str, node: str, ended: Facts) -> None:
    run = Run.objects.select_related("project").filter(id=run_id).first()
    # A trigger that finds nothing to build leaves no run. Its span never ends, so nobody gets to see it.
    if run is None:
        return
    facts = {**build_facts(run), **(step_facts(run, node) if node else plan_facts(run)), **ended}
    span.set_attributes(facts)
    if facts["datenstrecke.outcome"] in ("failed", "retried"):
        span.set_status(StatusCode.ERROR)
    span.end()


def build_describe(*, run_id: str) -> None:
    run = Run.objects.select_related("project").filter(id=run_id).first()
    if run and run.finished_at:
        begun, ended = nanoseconds(run.created_at), nanoseconds(run.finished_at)
        failed = run.status == Run.Status.FAILED
        span_record(run.id, BUILD, start=begun, end=ended, facts=build_facts(run), failed=failed)


def quietly(describe: Callable[..., None], *args: Any, **values: Any) -> None:
    """A trace is worth no run: what goes wrong with one is logged, and the run goes on."""
    try:
        describe(*args, **values)
    except Exception:
        logger.exception("a span is missing")


def part_trace(function: Callable, run_id: str, *args: Any) -> Any:
    """Call an activity inside of a span, for the plan or for one attempt of a step."""
    node = args[0] if args else ""
    span, ended = tracer().start_span(f"step {node}" if node else "plan"), {}
    with use_span(span, record_exception=False, set_status_on_exception=False):
        try:
            return function(run_id, *args)
        except BaseException as error:
            # The text of the error can quote data, so the span only says what kind of error it is.
            cancelled = is_cancelled_exception(error)
            ended = {
                "datenstrecke.outcome": "cancelled" if cancelled else "retried",
                "error.type": type(error).__name__,
            }
            raise
        finally:
            quietly(part_describe, span, run_id=run_id, node=node, ended=ended)


class RunTracing(Interceptor):
    """Every activity about a run belongs to its trace, so that its log lines have the ids. Some have a span."""

    def __init__(self) -> None:
        provider()

    def intercept_activity(self, next: ActivityInboundInterceptor) -> ActivityInboundInterceptor:
        class Inbound(ActivityInboundInterceptor):
            async def execute_activity(self, input: ExecuteActivityInput) -> Any:
                function, name = input.fn, activity.info().activity_type

                def traced(run_id: str, *args: Any) -> Any:
                    with use_span(run_span(UUID(run_id)), record_exception=False, set_status_on_exception=False):
                        if name in ("run_plan", "node_execute"):
                            return part_trace(function, run_id, *args)
                        result = function(run_id, *args)
                        if name == "run_finish":
                            quietly(build_describe, run_id=run_id)
                        return result

                if "run_id" in inspect.signature(function).parameters:
                    input.fn = traced
                return await super().execute_activity(input)

        return Inbound(next)


INTERCEPTORS = [RunTracing]
