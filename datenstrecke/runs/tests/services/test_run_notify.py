import pytest

from datenstrecke.connections.services import channel_set
from datenstrecke.projects import repositories
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.services import notifications
from datenstrecke.runs.services.notifications import run_notify
from datenstrecke.runs.services.runs import run_fail, run_finish
from datenstrecke.runs.tests.factories import NodeExecutionFactory, RunFactory


@pytest.fixture
def sent(shop, monkeypatch):
    """What goes out for a project whose manifest asks for failed runs."""
    manifest = repositories.file_read("shop", "main", "datenstrecke.yaml")[0]
    text = f"{manifest}\nnotify:\n  when: [run_failed]\n  to: [team]\n"
    repositories.commit_write("shop", "main", {"datenstrecke.yaml": text}, "Notify", "Olga", "")
    for name in ("team", "other"):
        channel_set(project=shop, name=name, kind="email", target=f"{name}@example.com", url="")
    messages = []
    monkeypatch.setattr(notifications, "channel_send", lambda **values: messages.append(values))
    return messages


def finished(project, environment="prod"):
    commit = repositories.commit_get("shop", "main").id
    return RunFactory(project=project, environment=environment, commit=commit, status=Run.Status.FAILED)


def test_the_manifest_says_who_hears_what(shop, sent):
    run = finished(shop)
    NodeExecutionFactory(run=run, node="sum_up", status=NodeExecution.Status.FAILED, error="no column kind")
    run_notify(run=run, event="run_failed")
    assert [(item["channel"].name, item["title"]) for item in sent] == [("team", "shop: a run failed in prod")]
    assert "sum_up: no column kind" in sent[0]["text"]
    run_notify(run=run, event="run_succeeded")
    assert len(sent) == 1


def test_a_run_that_cannot_be_planned_is_reported(shop, sent):
    run = finished(shop)
    run_fail(run_id=str(run.id), error="out of memory")
    run_finish(run_id=str(run.id), cancelled=False)
    assert [item["title"] for item in sent] == ["shop: a run failed in prod"]
    assert "out of memory" in sent[0]["text"]


def test_branches_are_quiet(shop, sent):
    run_notify(run=finished(shop, environment="work"), event="run_failed")
    assert sent == []
