"""What the end of a run in `prod` tells the channels."""

import pytest

from datenstrecke.connections.services import channel_set
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.runs.models import CheckResult, Run
from datenstrecke.runs.services import notifications, runs
from datenstrecke.runs.tests.factories import CheckResultFactory, RunFactory


@pytest.fixture
def sent(shop, monkeypatch):
    manifest = repositories.file_read("shop", "main", "datenstrecke.yaml")[0]
    text = f"{manifest}\nnotify:\n  when: [run_failed, check_warned]\n  to: [team]\n"
    repositories.commit_write("shop", "main", {"datenstrecke.yaml": text}, "Notify", "Olga", "")
    channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    messages = []
    monkeypatch.setattr(notifications, "channel_send", lambda **values: messages.append(values))
    return messages


@pytest.fixture
def run(shop, sent):
    commit = repositories.commit_get("shop", "main").id
    return RunFactory(project=shop, environment="prod", commit=commit, status=Run.Status.RUNNING)


def test_a_check_that_only_warns_is_reported(run, sent):
    warned = {"status": CheckResult.Status.FAILED, "severity": CheckResult.Severity.WARN}
    CheckResultFactory(run=run, node="scores", label="drift against model", detail="0.31 is above 0.2", **warned)
    assert runs.run_finish(run_id=str(run.id), cancelled=False) == "succeeded"
    assert [item["title"] for item in sent] == ["shop: a check warns in prod"]
    assert "scores: drift against model: 0.31 is above 0.2" in sent[0]["text"]


def test_a_check_that_passes_is_quiet(run, sent):
    CheckResultFactory(run=run, status=CheckResult.Status.PASSED, severity=CheckResult.Severity.WARN)
    assert runs.run_finish(run_id=str(run.id), cancelled=False) == "succeeded"
    assert sent == []


def test_a_mistake_that_stops_the_planning_is_reported(run, sent, monkeypatch):
    def refuse(**values):
        raise ApplicationError("The project has no uv.lock", code="no_lock")

    monkeypatch.setattr(runs, "run_task", refuse)
    assert runs.run_plan(run_id=str(run.id), beat=lambda: None) == []
    assert runs.run_finish(run_id=str(run.id), cancelled=False) == "failed"
    run.refresh_from_db()
    assert (run.error, run.finished_at is not None) == ("The project has no uv.lock", True)
    assert [item["title"] for item in sent] == ["shop: a run failed in prod"]
    assert "The project has no uv.lock" in sent[0]["text"]
