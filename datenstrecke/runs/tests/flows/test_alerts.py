"""Which messages a project gets when its runs fail, go on failing and recover."""

import pytest

from datenstrecke.connections.services.channels import channel_set
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Alert, CheckResult, NodeExecution, Run
from datenstrecke.runs.services import notifications, runs
from datenstrecke.runs.services.triggers import trigger_fire, trigger_run
from datenstrecke.runs.tests.factories import CheckResultFactory, NodeExecutionFactory, RunFactory
from datenstrecke.runs.tests.utils import build, manifest_add

RULES = """\
notify:
  - when: [run_failed, check_failed, run_recovered]
    to: [team]
  - when: [run_failed, run_recovered, run_succeeded, check_warned]
    to: [oncall, team]
"""
NIGHTLY = "triggers:\n  nightly: {cron: 0 5 * * *, build: [out]}\n"


@pytest.fixture
def sent(shop, monkeypatch):
    """The messages of a project with two rules, as channel and event."""
    manifest_add(NIGHTLY + RULES)
    for name in ("team", "oncall"):
        channel_set(project=shop, name=name, kind="email", target=f"{name}@example.com", url="")
    found = []

    def send(*, channel, event, **values):
        found.append((channel.name, event["event"]))
        return True

    monkeypatch.setattr(notifications, "channel_send", send)
    return found


@pytest.fixture
def finish(shop, sent):
    """Ends a run in `prod` and gives the messages that this caused, in the order of the channels."""

    def end(error="", *, trigger="nightly", targets=("out",), checks=False, warns=None, severity="warn", **params):
        commit = repositories.commit_get(folder_of("shop"), "main").id
        values = {"targets": [*targets], "params": params, "trigger": trigger}
        run = RunFactory(project=shop, environment="prod", commit=commit, status=Run.Status.RUNNING, **values)
        if error:
            text = f"checks failed: {error}" if checks else error
            NodeExecutionFactory(run=run, node="sum_up", status=NodeExecution.Status.FAILED, error=text)
        if warns is not None:
            status = CheckResult.Status.FAILED if warns else CheckResult.Status.PASSED
            CheckResultFactory(run=run, label="drift", severity=severity, status=status)
        sent.clear()
        runs.run_finish(run_id=str(run.id), cancelled=False)
        return sorted(sent)

    return end


BOTH_FAILED = [("oncall", "run_failed"), ("team", "run_failed")]


def test_two_rules_that_name_a_channel_send_one_message(finish):
    assert finish("no column kind") == BOTH_FAILED


def test_a_failure_that_goes_on_is_told_once_and_then_its_end(finish):
    assert finish("no column kind") == BOTH_FAILED
    assert finish("no column kind") == []
    assert finish("no route to host") == []
    assert finish() == [
        ("oncall", "run_recovered"), ("oncall", "run_succeeded"), ("team", "run_recovered"), ("team", "run_succeeded"),
    ]  # fmt: skip
    assert finish() == [("oncall", "run_succeeded"), ("team", "run_succeeded")]
    assert finish("no column kind") == BOTH_FAILED


def test_a_check_that_fails_is_another_message_than_a_broken_step(finish):
    assert finish("no column kind") == BOTH_FAILED
    assert finish("unique: kind", checks=True) == [("team", "check_failed")]
    assert finish("no column kind") == []


def test_builds_with_other_parameters_or_targets_are_told_apart(finish):
    assert finish("broken", region="eu") == BOTH_FAILED
    assert ("team", "run_recovered") not in finish(region="us")
    assert finish("broken", region="us") == BOTH_FAILED
    assert finish("broken", region="eu") == []
    assert finish("broken", targets=["totals"]) == BOTH_FAILED


def test_a_person_who_repairs_the_build_of_a_trigger_ends_the_alert(finish):
    assert finish("broken") == BOTH_FAILED
    assert ("team", "run_recovered") in finish(trigger="")


def test_a_channel_that_did_not_take_the_message_gets_the_next_one(finish, sent, monkeypatch):
    def refuse(*, channel, event, **values):
        sent.append((channel.name, event["event"]))
        return channel.name == "team"

    monkeypatch.setattr(notifications, "channel_send", refuse)
    assert finish("broken") == BOTH_FAILED
    assert finish("broken") == [("oncall", "run_failed")]


def test_a_warning_is_told_until_the_check_passes(finish):
    warned = [("oncall", "check_warned"), ("team", "check_warned")]
    assert [item for item in finish(warns=True) if item[1] == "check_warned"] == warned
    assert [item for item in finish(warns=True) if item[1] == "check_warned"] == []
    finish()
    assert [item for item in finish(warns=True) if item[1] == "check_warned"] == []
    finish(warns=False)
    assert [item for item in finish(warns=True) if item[1] == "check_warned"] == warned


def test_a_check_with_a_bound_that_warns_is_told_until_it_passes(finish):
    """Such a check blocks beyond its other bound, so a result that passed has the severity of the check."""
    assert ("team", "check_warned") in finish(warns=True)
    finish(warns=False, severity="error")
    assert ("team", "check_warned") in finish(warns=True)


def test_a_cancelled_run_says_nothing_and_changes_nothing(shop, finish, sent):
    finish("broken")
    run = RunFactory(project=shop, environment="prod", targets=["out"], status=Run.Status.RUNNING)
    sent.clear()
    runs.run_finish(run_id=str(run.id), cancelled=True)
    assert sent == []
    assert Alert.objects.count() == 1


def test_a_trigger_that_finds_everything_built_has_recovered(shop, owner, inline, finish, sent):
    finish("broken")
    # Somebody builds everything, which are other targets than those of the trigger.
    build(shop, owner, inline, environment="prod")
    sent.clear()
    assert inline(trigger_fire(slug="shop", name="nightly", scheduled_at=runs.timezone.now())) == "nothing"
    assert sorted(sent) == [("oncall", "run_recovered"), ("team", "run_recovered")]


def test_run_now_is_the_same_build_as_the_trigger(shop, owner, inline, finish, sent):
    finish("broken")
    run = trigger_run(project=shop, name="nightly", actor=owner)
    sent.clear()
    assert inline(str(run.id)) == "succeeded"
    assert ("team", "run_recovered") in sent


def test_a_message_links_to_the_run(shop, finish, monkeypatch, settings):
    settings.STUDIO_URL = "https://studio.example.com"
    links = []
    monkeypatch.setattr(notifications, "channel_send", lambda **values: links.append(values["link"]))
    finish("broken")
    run = Run.objects.get()
    assert set(links) == {f"https://studio.example.com/projects/shop/runs/{run.id}?env=prod"}
