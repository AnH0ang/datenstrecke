"""A forced build writes new rows for the same definition. The rows from before stay as they were."""

import sqlite3

import pytest

from datenstrecke.projects.tests.folders import Folder

FLOW = """\
datasets:
  orders:
    connection: crm
    table: orders
    refresh: never
    checks:
      - row_count: {min: 3}

transforms:
  sum_up:
    type: sql
    inputs: {n: orders}
    outputs: {data: total}
    query: SELECT SUM(amount) AS amount FROM n
"""


@pytest.fixture
def folder(folder: Folder) -> Folder:
    """A table that is read once. Only a forced build notices that it has other rows since then."""
    folder.write("connections.yaml", "crm: {type: database, url: 'sqlite:///data/crm.db'}\n")
    folder.write("flows/main.yaml", FLOW)
    rows_change(folder, 4)
    return folder


@pytest.fixture
def built(folder: Folder) -> Folder:
    assert folder.build() == {"orders": "built", "sum_up": "built"}
    return folder


def rows_change(folder: Folder, rows: int) -> None:
    with sqlite3.connect(folder.root / "data/crm.db") as crm:
        crm.execute("DROP TABLE IF EXISTS orders")
        crm.execute("CREATE TABLE orders (id INTEGER, amount REAL)")
        crm.executemany("INSERT INTO orders VALUES (?, 1.0)", [(number,) for number in range(rows)])


def rows_of(folder: Folder, dataset: str, env: str = "dev") -> list[tuple]:
    manifest = folder.workspace(env=env).snapshot(dataset)
    assert manifest
    return folder.local().store().scan(manifest).collect().rows()


def test_the_checks_judge_the_new_rows(built: Folder) -> None:
    before = built.local().current()
    rows_change(built, 1)
    assert not built.plan().work
    assert built.build(["orders"], force=True) == {"orders": "failed"}
    assert built.local().current() == before
    assert len(rows_of(built, "orders")) == 4
    # The current rows still fit the definition, so nothing is left to do.
    assert not built.plan().work


def test_what_reads_the_new_rows_is_built_again(built: Folder) -> None:
    rows_change(built, 5)
    plan = built.plan(["orders"], force=True)
    assert (plan.step("orders").action, plan.step("orders").reason) == ("build", "forced")
    assert built.build(["orders"], force=True) == {"orders": "built"}
    assert built.plan().step("sum_up").reason == "upstream rebuilt: orders"
    assert built.build() == {"orders": "reused", "sum_up": "built"}
    assert rows_of(built, "total") == [(5.0,)]
    assert not built.plan().work


def test_another_environment_keeps_its_rows(built: Folder) -> None:
    built.build(env="prod")
    rows_change(built, 5)
    built.build(force=True)
    assert (rows_of(built, "total"), rows_of(built, "total", "prod")) == ([(5.0,)], [(4.0,)])
    assert not built.plan(env="prod").work


def test_a_definition_that_comes_back_has_its_newest_good_rows(built: Folder) -> None:
    rows_change(built, 5)
    built.build(force=True)
    rows_change(built, 1)
    built.build(["orders"], force=True)
    # An environment that knows none of the snapshots takes the newest one that was good, not the first one.
    assert set(built.build(env="prod").values()) == {"reused"}
    assert rows_of(built, "total", "prod") == [(5.0,)]
    built.replace("flows/main.yaml", "SUM(amount) AS amount", "MAX(amount) AS amount")
    built.build()
    built.replace("flows/main.yaml", "MAX(amount) AS amount", "SUM(amount) AS amount")
    assert built.build() == {"orders": "reused", "sum_up": "reused"}
    assert rows_of(built, "total") == [(5.0,)]


def test_an_approval_counts_for_the_rows_that_were_approved(folder: Folder) -> None:
    folder.write("flows/main.yaml", FLOW.replace("row_count: {min: 3}", "approval: dev"))
    assert folder.build(approved=frozenset({"orders"}))["orders"] == "built"
    rows_change(folder, 1)
    assert folder.build(["orders"], force=True) == {"orders": "waiting"}
    assert len(rows_of(folder, "orders")) == 4


def test_a_dataset_that_keeps_a_snapshot_only_now_replaces_no_rows(folder: Folder) -> None:
    """One output of a step is there and the other is missing, so the step writes both again."""
    cut = """
  cut: {type: split, inputs: {data: orders}, outputs: {a: first, b: second}, into: {a: 0.5, b: 0.5}, by: [id]}
"""
    folder.write("flows/main.yaml", FLOW.replace("transforms:", "  second: {stored: false}\n\ntransforms:") + cut)
    folder.build()
    before = folder.local().current()["first"]
    folder.replace("flows/main.yaml", "  second: {stored: false}\n", "")
    assert folder.build()["cut"] == "built"
    after = folder.local().current()
    assert after["first"] == after["second"] != before
    assert not folder.plan().work
