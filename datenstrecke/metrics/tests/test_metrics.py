from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.services.pools import pools_setup
from datenstrecke.runs.tests.factories import NodeExecutionFactory, RunFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def pools(monkeypatch):
    pools_setup()
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [{"identity": pool, "seen_at": ""}])
    monkeypatch.setattr(temporal, "pool_waiting", lambda pool: {"default": 3}.get(pool, 0))


def lines(client, **options):
    """The answer without its comments. Prometheus asks for the API by a name of its own."""
    answer = client.get("/metrics", headers={"Host": "api:8000"}, **options)
    assert answer.status_code == 200
    return [line for line in answer.content.decode().splitlines() if not line.startswith("#")]


def test_nobody_gets_the_numbers_through_a_proxy(client):
    answer = client.get("/metrics", headers={"Host": "testserver", "X-Forwarded-For": "203.0.113.7"})
    assert (answer.status_code, answer.content) == (404, b"")


def test_runs_are_counted_by_state(client):
    now = timezone.now()
    ended = {"started_at": now - timedelta(seconds=30), "finished_at": now, "status": Run.Status.SUCCEEDED}
    first = RunFactory(environment="prod", **ended)
    project, slug = first.project, first.project.slug
    RunFactory(project=project, environment="prod", **ended)
    RunFactory(project=project, environment="one", status=Run.Status.QUEUED)
    RunFactory(project=project, environment="another", status=Run.Status.QUEUED)
    RunFactory(project=project, environment="prod", status=Run.Status.CANCELLED, finished_at=now)
    found = lines(client)
    good = f'{{environment="prod",project="{slug}",status="succeeded"}}'
    assert f"datenstrecke_runs{good} 2.0" in found
    assert f'datenstrecke_runs{{environment="dev",project="{slug}",status="queued"}} 2.0' in found
    assert f"datenstrecke_run_duration_seconds_count{good} 2.0" in found
    assert f"datenstrecke_run_duration_seconds_sum{good} 60.0" in found
    # It never started, so it has taken no time.
    assert not any("duration" in line and "cancelled" in line for line in found)


def test_pools_tell_what_waits_for_whom(client):
    values = {"type": "query", "action": "build", "reason": "", "fingerprint": "", "needs": []}
    step = {"node": "a", "outputs": ["a"], **values}
    plan = {"environment": "prod", "run_date": "2026-12-28", "params": {}, "targets": [], "steps": [step]}
    run = RunFactory(status=Run.Status.RUNNING, plan=plan)
    NodeExecutionFactory(run=run, node="a", status=NodeExecution.Status.RUNNING)
    found = lines(client)
    assert "datenstrecke_workflow_service_up 1.0" in found
    assert {line for line in found if "_pool_" in line and "default" in line} == {
        'datenstrecke_pool_workers{pool="default"} 1.0',
        'datenstrecke_pool_running_steps{pool="default"} 1.0',
        'datenstrecke_pool_waiting_tasks{pool="default"} 3.0',
    }


def test_the_rest_is_there_when_temporal_is_not(client, monkeypatch):
    def offline(pool):
        raise ApplicationError("Offline", code="temporal_offline")

    RunFactory()
    monkeypatch.setattr(temporal, "pool_waiting", offline)
    found = lines(client)
    assert "datenstrecke_workflow_service_up 0.0" in found
    assert not any("_pool_" in line for line in found)
    assert any(line.startswith("datenstrecke_runs{") for line in found)


def test_requests_are_counted_by_operation(client, client_of, owner):
    def count(name):
        return next((float(line.rsplit(" ", 1)[1]) for line in lines(client) if line.startswith(name)), 0)

    good = 'datenstrecke_http_requests_total{operation="project_list",status="200"}'
    refused = 'datenstrecke_http_requests_total{operation="project_list",status="401"}'
    timed = 'datenstrecke_http_request_duration_seconds_count{operation="project_list"}'
    before = [count(name) for name in (good, refused, timed)]
    address = reverse("api:projects:project-list")
    client_of(owner).get(address)
    client.get(address)
    assert [count(name) for name in (good, refused, timed)] == [before[0] + 1, before[1] + 1, before[2] + 2]
