"""Triggers without a schedule: after another one, and by a call."""

from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.connections.services import channel_set
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Run, TriggerState
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.services import notifications
from datenstrecke.runs.services.alerts import alert_open
from datenstrecke.runs.services.triggers import (
    trigger_fire,
    trigger_follow,
    trigger_pause,
    trigger_start,
    trigger_sync,
)
from datenstrecke.runs.services.webhooks import trigger_webhook_create
from datenstrecke.runs.tests.factories import RunFactory
from datenstrecke.runs.tests.utils import manifest_add

TRIGGERS = """\
triggers:
  nightly: {cron: 0 5 * * *, build: [totals]}
  report: {after: nightly, build: [out]}
  mail: {after: report, build: [out]}
  upload: {webhook: true, build: [out]}
notify:
  when: [trigger_missed]
  to: [team]
"""


@pytest.fixture
def started(shop, inline, monkeypatch, django_capture_on_commit_callbacks):
    """The workflows that something starts."""
    manifest_add(TRIGGERS)
    found = []
    monkeypatch.setattr(temporal, "workflow_start", lambda name, *args, id, **_: found.append((name, *args, id)))

    def collect(call):
        found.clear()
        with django_capture_on_commit_callbacks(execute=True):
            call()
        return found

    return collect


def succeeded(project, trigger):
    return RunFactory(project=project, environment="prod", trigger=trigger, status=Run.Status.SUCCEEDED)


def test_what_comes_after_a_trigger_starts_and_nothing_else(shop, started):
    before = succeeded(shop, "nightly")
    [(workflow, slug, name, run, id)] = started(lambda: trigger_follow(run_id=str(before.id)))
    assert (workflow, slug, name, id) == ("trigger", "shop", "report", f"trigger:{run}")
    follower = Run.objects.get(id=run)
    assert (follower.trigger, follower.targets, follower.created_by.label) == ("report", ["out"], "trigger")


def test_a_run_that_is_still_going_and_a_pause_hold_the_next_one_back(shop, started):
    before = succeeded(shop, "nightly")
    running = RunFactory(project=shop, environment="prod", trigger="report", status=Run.Status.RUNNING)
    assert started(lambda: trigger_follow(run_id=str(before.id))) == []
    with pytest.raises(ApplicationError, match="A run of the trigger report is still going"):
        trigger_start(project=shop, name="report")
    running.delete()
    trigger_pause(project=shop, name="report", paused=True)
    assert started(lambda: trigger_follow(run_id=str(before.id))) == []


def test_a_follower_that_cannot_start_is_reported(shop, started, monkeypatch):
    channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    sent = []
    monkeypatch.setattr(notifications, "channel_send", lambda **values: sent.append(values) or True)
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    repositories.commit_write(
        folder_of("shop"), "main", {"flows/main.yaml": flow.replace("query", "qery")}, "x", "Olga", ""
    )
    before = succeeded(shop, "nightly")
    assert started(lambda: trigger_follow(run_id=str(before.id))) == []
    trigger_follow(run_id=str(before.id))
    [message] = sent
    assert message["title"] == "shop: the trigger report did not run"
    assert message["text"].startswith("It should have started after nightly\nflows/main.yaml:")


def test_only_triggers_that_need_one_have_a_schedule(shop, started, inline, owner):
    inline.schedules["trigger:shop:report"] = {}
    trigger_webhook_create(project=shop, name="upload", actor=owner)
    TriggerState.objects.create(project=shop, name="nightly", due_at="2026-07-01T05:00Z")
    trigger_sync(project=shop)
    assert list(inline.schedules) == ["trigger:shop:nightly"]
    assert shop.trigger_webhooks.count() == 1
    assert TriggerState.objects.get().due_at is None


def test_the_address_and_the_alert_of_a_trigger_that_is_gone_end_with_it(shop, started, owner):
    trigger_webhook_create(project=shop, name="upload", actor=owner)
    alert_open(project=shop, event="trigger_missed", subject="gone")
    alert_open(project=shop, event="trigger_missed", subject="nightly")
    text = repositories.file_read(folder_of("shop"), "main", "datenstrecke.yaml")[0].replace(
        "webhook: true", "after: mail"
    )
    repositories.commit_write(folder_of("shop"), "main", {"datenstrecke.yaml": text}, "Edit", "Olga", "")
    trigger_sync(project=shop)
    assert not shop.trigger_webhooks.exists()
    assert [alert.subject for alert in shop.alerts.all()] == ["nightly"]


def test_a_trigger_waits_for_its_next_time_while_main_has_an_error(shop, started):
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    repositories.commit_write(
        folder_of("shop"), "main", {"flows/main.yaml": flow.replace("query", "qery")}, "x", "Olga", ""
    )
    assert trigger_fire(slug="shop", name="nightly", scheduled_at=timezone.now()) is None
    nightly = trigger_list(project=shop)[0][0]
    assert (nightly.name, nightly.error.split(":")[0]) == ("nightly", "flows/main.yaml")
    # It did not do what its schedule wants, so a rule for missed triggers still tells.
    assert TriggerState.objects.get(name="nightly").fired_at is None
    repositories.commit_write(folder_of("shop"), "main", {"flows/main.yaml": flow}, "x", "Olga", "")
    assert trigger_fire(slug="shop", name="nightly", scheduled_at=timezone.now())
    assert trigger_list(project=shop)[0][0].error == ""


def test_a_run_that_is_there_already_is_not_made_again(shop, started):
    """A worker can stop between making a run and saying so. Temporal then asks once more for the same time."""
    earlier, now = timezone.now() - timedelta(days=1), timezone.now()
    first = trigger_fire(slug="shop", name="nightly", scheduled_at=now)
    assert trigger_fire(slug="shop", name="nightly", scheduled_at=now) == first
    # What another time has left behind is built for another day.
    Run.objects.update(created_at=earlier)
    assert trigger_fire(slug="shop", name="nightly", scheduled_at=now) != first


def test_the_schedule_of_a_deleted_project_ends_when_it_fires(started, inline):
    inline.schedules["trigger:gone:nightly"] = {}
    assert trigger_fire(slug="gone", name="nightly", scheduled_at=timezone.now()) is None
    assert inline.schedules == {}
