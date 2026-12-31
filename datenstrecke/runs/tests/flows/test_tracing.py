"""The trace of a run, from the request that starts it to its end. Nothing is sent anywhere."""

import asyncio
import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest
from django.db import transaction
from django.urls import reverse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_OFF, ParentBased
from temporalio.client import OutboundInterceptor
from temporalio.testing import ActivityEnvironment
from temporalio.worker import ActivityInboundInterceptor, ExecuteActivityInput

from datenstrecke.integrations import telemetry, temporal
from datenstrecke.integrations.runtime import InfrastructureError
from datenstrecke.projects import repositories
from datenstrecke.runs import activities, tracing
from datenstrecke.runs.models import Run
from datenstrecke.runs.services import nodes, runs

SECRET = "nina@example.com owes 42"


def provider_with(exporter, sampler=None):
    provider = TracerProvider(sampler=sampler, id_generator=telemetry.RunIds())
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider


@pytest.fixture
def exported(monkeypatch):
    """The spans that a collector would get."""
    exporter = InMemorySpanExporter()
    provider = provider_with(exporter)
    monkeypatch.setattr(telemetry, "provider", lambda: provider)
    monkeypatch.setattr(tracing, "provider", lambda: provider)
    return exporter


@pytest.fixture
def start(inline, shop, owner, client_of, settings, monkeypatch):
    """Ask for a build through the API, with Temporal's client as far as it needs no server."""
    settings.MIDDLEWARE = ["datenstrecke.integrations.telemetry.RequestTracing", *settings.MIDDLEWARE]

    class Nowhere(OutboundInterceptor):
        def __init__(self):
            pass

        async def start_workflow(self, input):
            return None

    def workflow_start(name, *args, id, pool="default", **_):
        outbound = telemetry.StartTracing().intercept_client(Nowhere())
        temporal.waited(outbound.start_workflow(SimpleNamespace(workflow=name, id=id)))

    monkeypatch.setattr(temporal, "workflow_start", workflow_start)
    # A test never commits, but the workflow starts within the request.
    monkeypatch.setattr(transaction, "on_commit", lambda call: call())

    def call(env="work"):
        address = reverse("api:runs:run-create", args=["shop"], query={"env": env})
        answer = client_of(owner).post(address, {"targets": []}, format="json")
        assert answer.status_code == 200, answer.json()
        return Run.objects.get(id=answer.json()["id"])

    return call


def act(function, *args):
    """Run an activity as a worker does, with the interceptor around it."""

    class Last(ActivityInboundInterceptor):
        def __init__(self):
            pass

        async def execute_activity(self, input):
            # Temporal calls it in a thread. Here it is called below, where the database of the test is.
            return input.fn

    async def intercepted():
        inbound = tracing.RunTracing().intercept_activity(Last())
        return await inbound.execute_activity(ExecuteActivityInput(function, args, None, {}))

    environment = ActivityEnvironment()
    environment.info = replace(environment.info, activity_type=function.__name__, task_queue="default")
    return environment.run(asyncio.run(environment.run(intercepted)), *args)


def walk(run):
    """What the workflow does."""
    steps = act(activities.run_plan, str(run.id))
    for step in steps:
        act(activities.node_execute, str(run.id), step.node)
    return act(activities.run_finish, str(run.id), False)


def test_a_run_is_one_trace(start, exported):
    run = start()
    assert walk(run) == "succeeded"
    spans = {span.name: span for span in exported.get_finished_spans()}
    assert list(spans) == ["request", "plan", "step sum_up", "step export", "build"]
    assert len({span.context.trace_id for span in spans.values()}) == 1
    build = spans.pop("build")
    assert build.parent is None
    assert {span.parent.span_id for span in spans.values()} == {build.context.span_id}

    run.refresh_from_db()
    assert abs(build.end_time - build.start_time - (run.finished_at - run.created_at).total_seconds() * 1e9) < 1e6
    about = {"datenstrecke.run": str(run.id), "datenstrecke.project": "shop", "datenstrecke.environment": "dev"}
    assert dict(build.attributes) == {**about, "datenstrecke.outcome": "succeeded"}
    assert dict(spans["step sum_up"].attributes) == {
        **about,
        "datenstrecke.step": "sum_up",
        "datenstrecke.step.type": "query",
        "datenstrecke.step.action": "build",
        "datenstrecke.step.attempt": 1,
        "datenstrecke.pool": "default",
        "datenstrecke.outcome": "built",
    }
    assert (spans["plan"].attributes["datenstrecke.steps_to_run"], spans["plan"].attributes["datenstrecke.steps"]) == (
        2,
        3,
    )
    request = dict(spans["request"].attributes)
    assert (request["datenstrecke.operation"], request["http.response.status_code"]) == ("run_create", 200)


def test_another_run_is_another_trace(start, exported):
    walk(start())
    walk(start())
    assert len({span.context.trace_id for span in exported.get_finished_spans()}) == 2


def test_a_step_that_fails_says_so_without_its_error(start, exported, monkeypatch):
    run = start()
    act(activities.run_plan, str(run.id))

    def fail(**values):
        raise InfrastructureError(SECRET)

    monkeypatch.setattr(nodes, "run_task", fail)
    with pytest.raises(InfrastructureError):
        act(activities.node_execute, str(run.id), "sum_up")
    span = exported.get_finished_spans()[-1]
    assert (span.name, span.status.is_ok, span.status.description) == ("step sum_up", False, None)
    assert (span.attributes["datenstrecke.outcome"], span.attributes["error.type"]) == (
        "retried",
        "InfrastructureError",
    )
    # Then the project itself is at fault, which no attempt changes.
    run.nodes.update(status="failed", error=SECRET)
    run.error = SECRET
    run.save()
    act(activities.run_finish, str(run.id), False)
    build = exported.get_finished_spans()[-1]
    assert (build.name, build.status.is_ok) == ("build", False)
    assert SECRET not in "".join(span.to_json() for span in exported.get_finished_spans())


def test_no_span_holds_a_person_or_sql(start, exported, shop, owner):
    walk(start())
    written = "".join(span.to_json() for span in exported.get_finished_spans())
    for text in (owner.email, owner.first_name, "SUM(", "orders.parquet"):
        assert text not in written
    # A branch can have the name of a person.
    assert '"work"' not in written


def test_a_trigger_that_finds_nothing_to_build_leaves_no_trace(start, exported, shop, owner):
    walk(start("prod"))
    exported.clear()
    run = runs.run_create(project=shop, environment="prod", actor=owner, trigger="nightly")
    assert act(activities.run_plan, str(run.id)) == []
    act(activities.run_finish, str(run.id), False)
    assert exported.get_finished_spans() == ()


def test_a_trace_that_goes_wrong_fails_no_run(start, exported, monkeypatch):
    run = start()

    def fail(run):
        raise RuntimeError("no trace today")

    monkeypatch.setattr(tracing, "build_facts", fail)
    assert walk(run) == "succeeded"


def test_log_lines_have_the_ids(start, exported, monkeypatch):
    seen = {}
    logged = repositories.checkout

    def checkout(*args):
        seen["step"] = telemetry.ids_now()
        return logged(*args)

    started = temporal.workflow_start
    monkeypatch.setattr(
        temporal, "workflow_start", lambda *a, **k: (started(*a, **k), seen.update(request=telemetry.ids_now()))
    )
    monkeypatch.setattr(repositories, "checkout", checkout)
    run = start()
    act(activities.run_plan, str(run.id))
    request, plan = exported.get_finished_spans()
    for span, ids in ((request, seen["request"]), (plan, seen["step"])):
        assert ids == {"trace_id": f"{span.context.trace_id:032x}", "span_id": f"{span.context.span_id:016x}"}
    assert telemetry.ids_now() == {}


def test_a_request_that_starts_no_run_leaves_no_trace(exported, settings, owner, client_of):
    settings.MIDDLEWARE = ["datenstrecke.integrations.telemetry.RequestTracing", *settings.MIDDLEWARE]
    client_of(owner).get(reverse("api:projects:project-list"))
    assert exported.get_finished_spans() == ()


def test_every_process_takes_the_same_decision_of_the_sampler(start, exported, monkeypatch):
    provider = provider_with(exported, sampler=ParentBased(ALWAYS_OFF))
    monkeypatch.setattr(telemetry, "provider", lambda: provider)
    walk(start())
    assert exported.get_finished_spans() == ()


@pytest.mark.parametrize(("endpoint", "loaded"), [("", False), ("http://localhost:4318", True)])
def test_without_a_collector_nothing_of_it_is_loaded(endpoint, loaded):
    """In a process of its own, because this one has loaded everything."""
    code = """
import sys, django
django.setup()
from django.core.wsgi import get_wsgi_application
get_wsgi_application()
from datenstrecke.integrations import temporal
temporal.collected("workflows", "WORKFLOWS"), temporal.collected("activities", "ACTIVITIES")
import structlog
structlog.get_logger("x").info("a line")
print(any(name.startswith("opentelemetry") for name in sys.modules))
"""
    environment = {
        "DJANGO_SETTINGS_MODULE": "config.django.base",
        "DJANGO_SECRET_KEY": "x",
        "OTEL_EXPORTER_OTLP_ENDPOINT": endpoint,
    }
    done = subprocess.run([sys.executable, "-c", code], env=environment, capture_output=True, text=True, check=True)
    assert done.stdout.splitlines()[-1] == str(loaded)
