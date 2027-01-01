"""Runs that take too long, triggers that did not fire when they should have, and datasets that got too old."""

from datetime import UTC, datetime, timedelta

import pytest

from datenstrecke.connections.services.channels import channel_set
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Alert, Approval, NodeExecution, Pointer, Run, TriggerState
from datenstrecke.runs.services import notifications, runs
from datenstrecke.runs.services.lateness import lateness_check
from datenstrecke.runs.services.triggers import trigger_fired
from datenstrecke.runs.tests.factories import (
    ApprovalFactory,
    NodeExecutionFactory,
    PointerFactory,
    RunFactory,
    SnapshotFactory,
)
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
    commit = repositories.commit_get(folder_of("shop"), "main").id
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


FRESHNESS = """\
notify:
  - when: [dataset_outdated]
    to: [team]
"""


@pytest.fixture
def watch(shop, monkeypatch):
    """`totals` may get 26 hours old. Looks at a time, and gives the messages that this caused."""
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    promised = flow.replace("  totals:\n", "  totals:\n    owner: Sales team\n    max_age: 26h\n")
    repositories.commit_write(folder_of("shop"), "main", {"flows/main.yaml": promised}, "Promise", "Olga", "")
    manifest_add(FRESHNESS)
    channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    sent = []
    monkeypatch.setattr(notifications, "channel_send", lambda **values: sent.append(values) or True)

    def look(now):
        sent.clear()
        lateness_check(now=now)
        return [(item["title"], item["text"].split("\n"), item["event"]["event"]) for item in sent]

    return look


def built(project, at, environment="prod"):
    """The current snapshot of `totals`, built at a time."""
    snapshot = SnapshotFactory(project=project, node="totals", built_at=at)
    Pointer.objects.filter(project=project, environment=environment, node="totals").delete()
    return PointerFactory(snapshot=snapshot, environment=environment)


def test_a_dataset_that_gets_too_old_is_told_once_until_it_is_fresh_again(shop, watch):
    day = timedelta(days=1)
    built(shop, NOW)
    assert watch(NOW + 26 * 60 * MINUTE) == []
    assert watch(NOW + (26 * 60 + 5) * MINUTE) == [
        (
            "shop: totals is too old in prod",
            [
                "Its snapshot is from 2026-07-01 05:00 UTC, 26 h 5 min ago. It may get 26h old",
                "Owner: Sales team",
            ],
            "dataset_outdated",
        )
    ]
    assert watch(NOW + 3 * day) == []
    built(shop, NOW + 3 * day)
    assert watch(NOW + 3 * day + 2 * MINUTE) == [
        (
            "shop: totals is fresh again in prod",
            ["Its snapshot is from 2026-07-04 05:00 UTC, 2 min ago. It may get 26h old", "Owner: Sales team"],
            "dataset_fresh",
        )
    ]
    assert watch(NOW + 3 * day + 7 * MINUTE) == []
    assert len(watch(NOW + 5 * day)) == 1


def test_the_age_of_a_branch_and_of_what_was_never_built_is_nobodys_business(shop, watch):
    built(shop, NOW, environment="work")
    assert watch(NOW + timedelta(days=9)) == []


def test_a_promise_that_is_gone_ends_quietly(shop, watch):
    built(shop, NOW)
    assert len(watch(NOW + timedelta(days=9))) == 1
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    without = {"flows/main.yaml": flow.replace("    max_age: 26h\n", "")}
    repositories.commit_write(folder_of("shop"), "main", without, "Promise nothing", "Olga", "")
    assert watch(NOW + timedelta(days=9)) == []
    assert not Alert.objects.exists()


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (NodeExecution.Status.WAITING, "A newer snapshot waits for an approval"),
        (NodeExecution.Status.FAILED, "Its last build failed: no column kind"),
    ],
)
def test_the_message_says_why_nothing_newer_came(shop, watch, status, reason):
    built(shop, NOW)
    run = RunFactory(project=shop, environment="prod")
    NodeExecutionFactory(run=run, node="sum_up", status=status, error="no column kind")
    [(_, lines, _)] = watch(NOW + timedelta(days=9))
    assert lines[0].endswith("9 d 0 h ago. It may get 26h old")
    assert lines[1:] == [reason, "Owner: Sales team"]


def test_a_rule_from_before_hears_nothing_about_ages(shop, check):
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    promised = {"flows/main.yaml": flow.replace("  totals:\n", "  totals:\n    max_age: 1h\n")}
    repositories.commit_write(folder_of("shop"), "main", promised, "Promise", "Olga", "")
    built(shop, NOW)
    assert check(NOW + 2 * 60 * MINUTE) == []
    assert not Alert.objects.exists()
