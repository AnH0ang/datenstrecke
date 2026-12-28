"""Runs that take too long, and triggers that did not fire when they should have."""

from datetime import UTC, datetime, timedelta

import pytest

from datenstrecke.connections.services import channel_set
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.runs.models import Alert, Approval, NodeExecution, Run, TriggerState
from datenstrecke.runs.services import notifications, runs
from datenstrecke.runs.services.lateness import lateness_check
from datenstrecke.runs.services.triggers import trigger_fired
from datenstrecke.runs.tests.factories import ApprovalFactory, NodeExecutionFactory, RunFactory
from datenstrecke.runs.tests.utils import manifest_add

NOW = datetime(2026, 7, 1, 5, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
MANIFEST = """\
triggers:
  nightly: {cron: 0 5 * * *, build: [out]}
  new_orders: {watch: {datasets: [orders], every: 5m}, timezone: Europe/Berlin, build: [out]}
  report: {after: nightly, build: [out]}
notify:
  when: [run_slow, trigger_missed]
  to: [team]
"""


@pytest.fixture
def schedules(monkeypatch):
    """The next time of each schedule, as Temporal knows it."""
    found = {"trigger:shop:nightly": NOW}
    monkeypatch.setattr(temporal, "schedule_list", lambda prefix: dict(found))
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [{"identity": "test"}])
    return found


@pytest.fixture
def check(shop, schedules, monkeypatch):
    """Looks at a time, and gives the messages that this caused."""
    manifest_add(MANIFEST)
    channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    sent = []
    monkeypatch.setattr(notifications, "channel_send", lambda **values: sent.append(values) or True)

    def look(now):
        sent.clear()
        lateness_check(now=now)
        return [(item["title"], item["text"].split("\n")) for item in sent]

    return look


def started(project, minutes, status=Run.Status.RUNNING, environment="prod", **values):
    """A run whose one step has taken this long at `NOW`."""
    commit = repositories.commit_get("shop", "main").id
    begun = NOW - minutes * MINUTE
    done = {"finished_at": NOW} if status == Run.Status.SUCCEEDED else {}
    run = RunFactory(
        project=project, environment=environment, commit=commit, status=status, started_at=begun, **done, **values
    )
    state = NodeExecution.Status.BUILT if done else NodeExecution.Status.RUNNING
    NodeExecutionFactory(run=run, node="sum_up", status=state, started_at=begun, **done)
    return run


def test_a_run_is_slow_once_after_twice_its_time_and_ten_minutes(shop, check):
    started(shop, 30, Run.Status.SUCCEEDED)
    run = started(shop, 60, trigger="nightly")
    assert check(NOW) == []
    [(title, lines)] = check(NOW + MINUTE)
    assert title == "shop: a run takes longer than usual in prod"
    assert lines == [
        f"Run {run.id}, started by trigger nightly",
        "It has been running for 1 h 1 min, and usually takes 30 min",
        "Running now: sum_up",
    ]
    assert check(NOW + 5 * MINUTE) == []
    runs.run_finish(run_id=str(run.id), cancelled=False)
    assert not Alert.objects.filter(event="run_slow").exists()


def test_a_short_run_has_ten_minutes_more(shop, check):
    started(shop, 1, Run.Status.SUCCEEDED)
    started(shop, 11)
    assert check(NOW) == []
    assert len(check(NOW + MINUTE)) == 1


def test_only_builds_of_prod_tell_what_is_usual(shop, check):
    started(shop, 1, Run.Status.SUCCEEDED, environment="work")
    started(shop, 600)
    assert check(NOW) == []


def test_the_time_that_a_person_takes_does_not_count(shop, check):
    started(shop, 1, Run.Status.SUCCEEDED)
    run = started(shop, 600)
    approval = ApprovalFactory(run=run, status=Approval.Status.APPROVED, decided_at=NOW)
    Approval.objects.filter(id=approval.id).update(created_at=NOW - 595 * MINUTE)
    assert check(NOW) == []


def test_a_trigger_that_did_not_fire_is_told_once_until_it_does(shop, check, schedules):
    assert check(NOW - MINUTE) == []
    schedules["trigger:shop:nightly"] = NOW + timedelta(days=1)
    assert check(NOW + 5 * MINUTE) == []
    [(title, lines)] = check(NOW + 10 * MINUTE)
    assert (title, lines) == (
        "shop: the trigger nightly did not run",
        ["It should have started at 2026-07-01 05:00 UTC"],
    )
    schedules["trigger:shop:nightly"] = NOW + timedelta(days=2)
    assert check(NOW + timedelta(days=1, minutes=10)) == []
    trigger_fired(project=shop, name="nightly", scheduled_at=NOW + timedelta(days=2))
    schedules["trigger:shop:nightly"] = NOW + timedelta(days=3)
    assert check(NOW + timedelta(days=2, minutes=10)) == []
    assert not Alert.objects.exists()
    assert len(check(NOW + timedelta(days=3, minutes=10))) == 1


def test_a_trigger_that_fires_in_time_is_fine(shop, check, schedules):
    check(NOW - MINUTE)
    trigger_fired(project=shop, name="nightly", scheduled_at=NOW)
    assert check(NOW + 10 * MINUTE) == []


def test_a_run_that_was_still_going_is_no_missed_trigger(shop, check, schedules):
    check(NOW - MINUTE)
    run = started(shop, 60, trigger="nightly")
    Run.objects.filter(id=run.id).update(
        created_at=NOW - 60 * MINUTE, finished_at=NOW + 2 * MINUTE, status=Run.Status.SUCCEEDED
    )
    assert check(NOW + 10 * MINUTE) == []


def test_a_paused_trigger_misses_nothing(shop, check, schedules):
    check(NOW - MINUTE)
    TriggerState.objects.update(paused=True)
    assert check(NOW + 10 * MINUTE) == []
    assert TriggerState.objects.get(name="nightly").due_at is None


def test_the_message_names_what_is_in_the_way(shop, check, schedules, monkeypatch):
    schedules["trigger:shop:new_orders"] = NOW
    check(NOW - MINUTE)
    TriggerState.objects.filter(name="new_orders").update(error="Connection files has no binding in prod")
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [])
    assert dict(check(NOW + 10 * MINUTE)) == {
        "shop: the trigger nightly did not run": [
            "It should have started at 2026-07-01 05:00 UTC",
            "No worker of the default pool is online",
        ],
        "shop: the trigger new_orders did not run": [
            "It should have looked at its data at 2026-07-01 07:00 Europe/Berlin",
            "Connection files has no binding in prod",
        ],
    }


def test_a_broken_project_does_not_silence_the_others(shop, check, schedules):
    broken = ProjectFactory(slug="broken")
    channel_set(project=broken, name="team", kind="email", target="team@example.com", url="")
    schedules["trigger:shop:nightly"] = NOW
    assert check(NOW - MINUTE) == []
    assert len(check(NOW + 10 * MINUTE)) == 1


def test_nobody_is_asked_when_no_rule_wants_to_know(shop, monkeypatch):
    channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    monkeypatch.setattr(temporal, "schedule_list", lambda prefix: pytest.fail("nobody asked"))
    lateness_check()
    assert not TriggerState.objects.exists()
