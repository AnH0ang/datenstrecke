"""A trigger that looks at files: what it takes for a change, and what it starts."""

import os
import sqlite3
from datetime import UTC, datetime, timedelta

import polars as pl
import pytest

from datenstrecke.connections.models import Binding
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Run, TriggerState
from datenstrecke.runs.services.triggers import trigger_pause, trigger_sync
from datenstrecke.runs.services.watches import Look, trigger_look
from datenstrecke.runs.tests.utils import manifest_add

NOW = datetime(2026, 7, 1, 22, 30, tzinfo=UTC)
TRIGGER = """\
triggers:
  new_orders:
    watch: {datasets: [orders], every: 5m}
    timezone: Europe/Berlin
    build: [out]
"""


@pytest.fixture
def look(shop, inline):
    manifest_add(TRIGGER)
    return lambda name="new_orders": trigger_look(slug="shop", name=name, now=NOW, beat=lambda: None)


@pytest.fixture
def orders(shop):
    """Writes the file with the orders again, with as many rows as somebody wants."""
    path = shop.data_folder / "files" / "orders.parquet"

    def write(rows):
        pl.DataFrame({"id": [*range(rows)], "kind": ["a"] * rows, "amount": [1.0] * rows}).write_parquet(path)

    write.path = path
    return write


def test_a_change_starts_a_run_once_it_looks_the_same_twice(shop, look, orders, inline):
    # The first look finds out how things are.
    assert look() == Look()
    assert look() == Look()
    orders(100)
    assert look() == Look(again=True)
    # Somebody is still writing.
    orders(200)
    assert look() == Look(again=True)
    started = look()
    run = Run.objects.get()
    assert started == Look(run=str(run.id))
    assert (run.trigger, run.targets, run.environment, run.created_by.label) == (
        "new_orders", ["out"], "prod", "trigger",
    )  # fmt: skip
    assert run.run_date.isoformat() == "2026-07-02"
    assert inline(started.run) == "succeeded"
    assert look() == Look()
    assert Run.objects.count() == 1


def test_a_query_needs_no_second_look(shop, inline):
    people = shop.data_folder / "people.db"

    def write(count):
        with sqlite3.connect(people) as database:
            database.execute("CREATE TABLE IF NOT EXISTS people (id INTEGER)")
            database.executemany("INSERT INTO people VALUES (?)", [[number] for number in range(count)])

    write(1)
    binding = {"type": "database", "url": f"sqlite:///{people}"}
    connection_set(project=shop, name="crm", description="", bindings={"prod": binding})
    manifest_add(
        "triggers:\n  people: {watch: {connection: crm, query: SELECT COUNT(*) FROM people}, build: [totals]}\n"
    )
    assert trigger_look(slug="shop", name="people", now=NOW, beat=lambda: None) == Look()
    write(1)
    assert trigger_look(slug="shop", name="people", now=NOW, beat=lambda: None).run


def test_a_missing_file_starts_nothing_and_the_same_one_is_no_change(look, orders):
    look()
    before, stamp = orders.path.read_bytes(), orders.path.stat()
    orders.path.unlink()
    assert look() == Look()
    orders.path.write_bytes(before)
    os.utime(orders.path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert look() == Look()


def test_the_first_file_is_a_change(look, orders):
    orders.path.unlink()
    assert look() == Look()
    orders(5)
    assert look() == Look(again=True)
    assert look().run


def test_a_changed_watch_starts_from_what_is_there(shop, look, orders):
    look()
    orders(5)
    manifest = repositories.file_read(folder_of("shop"), "main", "datenstrecke.yaml")[0]
    # How often it looks is no other question.
    text = manifest.replace("every: 5m", "every: 1h")
    repositories.commit_write(folder_of("shop"), "main", {"datenstrecke.yaml": text}, "Edit", "Olga", "")
    assert look() == Look(again=True)
    text = manifest.replace("datasets: [orders]", "datasets: [orders, orders]")
    repositories.commit_write(folder_of("shop"), "main", {"datenstrecke.yaml": text}, "Edit", "Olga", "")
    assert look() == Look()
    assert look() == Look()


def test_a_look_that_fails_says_why_and_the_next_one_goes_on(shop, look, orders):
    look()
    files = shop.connections.get(name="files")
    files.bindings.filter(kind="prod").delete()
    orders(5)
    assert look() == Look()
    state = TriggerState.objects.get()
    assert state.error == "Connection files has no binding in prod"
    Binding.objects.create(connection=files, kind="prod", type="local", config={"root": str(orders.path.parent)})
    assert look() == Look(again=True)
    state.refresh_from_db()
    assert state.error == ""


def test_a_pause_between_two_looks_starts_nothing(shop, look, orders):
    look()
    orders(5)
    assert look() == Look(again=True)
    trigger_pause(project=shop, name="new_orders", paused=True)
    assert look() == Look()
    trigger_pause(project=shop, name="new_orders", paused=False)
    assert look().run


def test_a_run_that_nobody_has_walked_is_taken_up_again(look, orders):
    look()
    orders(5)
    look()
    first = look()
    assert look() == first
    assert Run.objects.count() == 1


def test_a_trigger_that_is_gone_loses_its_schedule(shop, look, inline):
    trigger_sync(project=shop)
    schedule = inline.schedules["trigger:shop:new_orders"]
    assert (schedule["workflow"], schedule["every"], schedule["cron"]) == ("watch", timedelta(minutes=5), None)
    inline.schedules["trigger:shop:gone"] = {}
    assert look("gone") == Look()
    assert list(inline.schedules) == ["trigger:shop:new_orders"]
