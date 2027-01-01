import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_execute, task_run
from datenstrecke.integrations import runtime, temporal
from datenstrecke.integrations.runtime import InfrastructureError


def test_an_empty_pool_is_said_at_once(shop, monkeypatch):
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [])
    with pytest.raises(ApplicationError) as caught:
        task_run(project=shop, environment="work", task="inspect")
    assert caught.value.code == "pool_offline"


def test_an_error_of_the_worker_reaches_the_caller(shop, inline):
    with pytest.raises(ApplicationError) as caught:
        task_run(project=shop, environment="work", task="plan", targets=["nope"])
    assert "nope" in caught.value.message


def test_a_worker_answers_also_when_the_project_is_gone(db):
    request = {"project": "gone", "environment": "work", "commit": "x", "task": "plan"}
    answer = task_execute(request=request, beat=lambda: None)
    assert answer == {"value": None, "error": "Not found.", "code": "not_found"}


def test_a_broken_worker_is_no_error_of_the_project(shop, inline, monkeypatch):
    def killed(*args, **values):
        raise InfrastructureError("The process was killed")

    monkeypatch.setattr(runtime, "process_wait", killed)
    with pytest.raises(ApplicationError) as caught:
        task_run(project=shop, environment="work", task="plan")
    assert (caught.value.code, caught.value.message) == ("infrastructure", "The process was killed")
