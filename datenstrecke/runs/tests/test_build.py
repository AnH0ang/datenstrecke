"""Fingerprints, actions, reasons, checks and what a failure does to the steps after it."""

import sqlite3
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.projects.tests.folders import Folder
from datenstrecke.transforms.split import Split

FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}
  kinds: {connection: files, path: kinds.csv}

  named:
    checks:
      - unique: [id]

  out:
    connection: files
    path: out/total.csv

transforms:
  label:
    type: query
    inputs: {data: orders, kinds: kinds}
    outputs: {data: named}
    ops:
      - join: {with: kinds, on: [kind], how: left}

  sum_up:
    type: sql
    inputs: {n: named}
    outputs: {data: total}
    query: SELECT label, SUM(amount) AS amount FROM n GROUP BY label

  export:
    type: sync
    inputs: {data: total}
    outputs: {data: out}
"""
READ = {"orders": "inlined", "kinds": "inlined"}


@pytest.fixture
def built(folder: Folder) -> Folder:
    folder.write("flows/main.yaml", FLOW)
    assert folder.build() == {**READ, "label": "built", "sum_up": "built", "export": "built"}
    return folder


def test_a_second_plan_builds_nothing(built: Folder) -> None:
    assert not built.plan().work
    assert set(built.actions().values()) == {"inline", "reuse"}


def test_a_step_names_the_datasets_it_writes(built: Folder) -> None:
    plan = built.plan()
    assert {step.node: step.outputs for step in plan.steps} == {
        "orders": ["orders"], "kinds": ["kinds"], "label": ["named"], "sum_up": ["total"], "export": ["out"],
    }  # fmt: skip
    assert set(built.local().current()) == {"named", "total", "out"}
    assert built.local().current() == {name: plan.fingerprints()[name] for name in ("named", "total", "out")}


def test_an_external_dataset_is_written_to_its_connection(built: Folder) -> None:
    assert pl.read_csv(built.root / "data/out/total.csv").height == 3


def test_a_description_rebuilds_nothing(built: Folder) -> None:
    built.replace("flows/main.yaml", "  named:\n", "  named:\n    description: With labels\n")
    built.replace("flows/main.yaml", "  label:\n", "  label:\n    description: Adds the label\n")
    assert not built.plan().work


def test_a_changed_definition_rebuilds_what_follows(built: Folder) -> None:
    built.replace("flows/main.yaml", "how: left", "how: inner")
    reasons = {step.node: step.reason for step in built.plan().work}
    assert reasons == {
        "label": "definition changed", "sum_up": "upstream rebuilt: named", "export": "upstream rebuilt: total",
    }  # fmt: skip


def test_another_place_writes_again(built: Folder) -> None:
    built.replace("flows/main.yaml", "path: out/total.csv", "path: out/sums.csv")
    assert built.plan().step("export").reason == "definition changed"
    built.build()
    assert pl.read_csv(built.root / "data/out/sums.csv").height == 3


def test_a_changed_source_is_noticed(built: Folder) -> None:
    pl.DataFrame({"kind": ["a"], "label": ["Ananas"]}).write_csv(built.root / "data/kinds.csv")
    assert built.plan().step("label").reason == "upstream changed: kinds"


def test_a_new_check_runs_without_a_rebuild(built: Folder) -> None:
    built.replace("flows/main.yaml", "- unique: [id]", "- unique: [id]\n      - not_null: [label]")
    step = built.plan().step("label")
    assert (step.action, step.reason) == ("reuse", "1 check to run")
    assert built.build() == {**READ, "label": "failed", "sum_up": "skipped", "export": "skipped"}


def test_a_plan_says_that_a_snapshot_waits_for_a_person(built: Folder) -> None:
    built.replace("flows/main.yaml", "- unique: [id]", "- unique: [id]\n      - approval: dev")
    assert built.plan().step("label").reason == "waits for an approval"
    assert built.build()["label"] == "waiting"
    assert built.plan().step("label").reason == "waits for an approval"
    built.replace("flows/main.yaml", "- approval: dev", "- approval: dev\n      - not_null: [label]")
    assert built.plan().step("label").reason == "1 check to run; waits for an approval"
    # Where nobody is asked, it is a check like any other, which passes at once.
    built.replace("flows/main.yaml", "- approval: dev\n      - not_null: [label]", "- approval: prod")
    assert built.plan().step("label").reason == "1 check to run"
    assert built.build()["label"] == "reused"


def test_a_failed_check_keeps_the_old_snapshot(built: Folder) -> None:
    before = built.local().current()["named"]
    built.replace("flows/main.yaml", "how: left}", "how: left}\n      - limit: 2")
    built.replace("flows/main.yaml", "- unique: [id]", "- row_count: {min: 3}")
    assert built.build(["named"])["label"] == "failed"
    assert built.local().current()["named"] == before
    # The snapshot exists, so the next build does not compute it again. The check still stands in the way.
    assert built.actions(["named"])["label"] == "reuse"
    assert built.build(["named"])["label"] == "failed"


def test_a_failed_check_writes_nothing_outside_the_store(folder: Folder) -> None:
    folder.write("flows/main.yaml", FLOW.replace("    path: out/total.csv", "    path: out/total.csv\n    checks:\n"
               "      - row_count: {min: 99}"))  # fmt: skip
    assert folder.build()["export"] == "failed"
    assert not (folder.root / "data/out/total.csv").exists()
    assert "out" not in folder.local().current()


def test_a_warning_does_not_block(built: Folder) -> None:
    built.replace("flows/main.yaml", "- unique: [id]", "- row_count: {min: 99}\n        severity: warn")
    assert built.build()["label"] == "reused"
    assert not built.plan().work


def test_another_environment_reuses_every_snapshot(built: Folder) -> None:
    (built.root / "data/out/total.csv").unlink()
    assert set(built.build(env="prod").values()) == {"inlined", "reused"}
    assert built.local("prod").current() == built.local().current()
    # The snapshot is shared, but the place belongs to the environment, so it is written there as well.
    assert pl.read_csv(built.root / "data/out/total.csv").height == 3


def test_force_builds_the_target_only(built: Folder) -> None:
    assert built.actions(["total"], force=True) == {
        "orders": "inline", "kinds": "inline", "label": "reuse", "sum_up": "build",
    }  # fmt: skip


def test_a_transform_is_a_target_as_well(built: Folder) -> None:
    assert built.actions(["sum_up"]) == built.actions(["total"])
    assert set(built.actions(["main"])) == {"orders", "kinds", "label", "sum_up", "export"}


def test_independent_branches_continue(folder: Folder) -> None:
    other = "\n  cut: {type: query, inputs: {data: orders}, outputs: {data: first}, ops: [{limit: 1}]}\n"
    folder.write("flows/main.yaml", FLOW.replace("SELECT label", "SELECT nope") + other)
    statuses = folder.build()
    assert (statuses["sum_up"], statuses["export"], statuses["cut"]) == ("failed", "skipped", "built")


def test_a_dataset_without_a_snapshot_is_read_through(folder: Folder) -> None:
    folder.write("flows/main.yaml", FLOW.replace("    checks:\n      - unique: [id]", "    stored: false"))
    assert folder.build() == {**READ, "label": "inlined", "sum_up": "built", "export": "built"}
    assert "named" not in folder.local().current()
    assert folder.plan().step("sum_up").needs == []


def test_a_transform_on_request_may_keep_no_snapshot(folder: Folder) -> None:
    text = FLOW.replace("    checks:\n      - unique: [id]", "    stored: false")
    folder.write("flows/main.yaml", text.replace("    type: query\n", "    type: query\n    rebuild: explicit\n"))
    assert folder.build(["total"]) == {**READ, "label": "inlined", "sum_up": "built"}


def test_the_outputs_of_a_step_move_together(folder: Folder) -> None:
    parts = """
  cut:
    type: split
    inputs: {data: orders}
    outputs: {a: first, b: second}
    into: {a: 0.5, b: 0.5}
    by: [id]
"""
    folder.write("flows/main.yaml", FLOW + parts)
    assert folder.build()["cut"] == "built"
    before = folder.local().current()
    assert before["first"] == before["second"]
    folder.replace("flows/main.yaml", "into: {a: 0.5, b: 0.5}", "into: {a: 0.75, b: 0.25}")
    folder.replace("flows/main.yaml", "  out:\n", "  second:\n    checks:\n      - row_count: {min: 4}\n\n  out:\n")
    assert folder.build()["cut"] == "failed"
    assert folder.local().current() == before


def test_static_check_reads_no_rows(built: Folder) -> None:
    built.replace("flows/main.yaml", "SUM(amount)", "SUM(amuont)")
    checked = built.check()
    assert [(item.node, item.field, item.line, item.message) for item in checked.diagnostics] == [
        ("sum_up", "query", 25, "Column amuont not found. Did you mean amount?")
    ]
    assert checked.schemas["named"] == {"id": "Int64", "kind": "String", "amount": "Float64", "label": "String"}
    assert checked.schemas["orders"] == {"id": "Int64", "kind": "String", "amount": "Float64"}
    assert len(checked.ops["label"]) == 2


def test_static_check_finds_a_type_error(folder: Folder) -> None:
    folder.write("flows/main.yaml", FLOW.replace("- unique: [id]", "- expr: kind > 3"))
    found = folder.check().diagnostics
    assert [(item.node, item.field) for item in found] == [("named", "checks.0.expr")]


def test_missing_binding_warns_where_a_transform_writes(folder: Folder) -> None:
    folder.write(
        "flows/main.yaml", FLOW.replace("    connection: files\n    path: out", "    connection: dwh\n    path: out")
    )
    found = folder.check().diagnostics
    assert [(item.node, item.severity, item.code) for item in found] == [("out", "warning", "no_binding")]


def test_paths_stay_inside_the_connection(folder: Folder) -> None:
    folder.write("flows/main.yaml", "datasets:\n  x: {connection: files, path: ../../etc/passwd}\n")
    assert "must stay inside" in folder.check().diagnostics[0].message


def test_the_split_never_changes() -> None:
    """Golden values. If this fails, every train and test part of every project would move."""
    transform = Split(
        inputs={"data": "x"}, outputs={"train": "a", "test": "b"}, into={"train": 0.8, "test": 0.2}, by=["id"], seed=7
    )
    places = transform.places(pl.DataFrame({"id": ["1", "2", None]}).to_struct("k"))
    assert [round(place, 6) for place in places] == GOLDEN
    frame = pl.LazyFrame({"id": list(range(10_000))})
    parts = transform.compile({"data": frame}, None)  # type: ignore[arg-type]
    train, test = parts["train"].collect(), parts["test"].collect()
    assert train.height + test.height == 10_000
    assert abs(train.height - 8_000) < 150


GOLDEN = [0.883918, 0.015951, 0.292856]


def test_python_code_changes_rebuild(folder: Folder) -> None:
    folder.write("steps/a.py", "import polars as pl\nfrom steps.b import FACTOR\n\n\ndef twice(orders: pl.LazyFrame) "
               "-> pl.LazyFrame:\n    return orders.with_columns(pl.col('amount') * FACTOR)\n")  # fmt: skip
    folder.write("steps/b.py", "FACTOR = 2\n")
    folder.write(
        "flows/main.yaml",
        "datasets:\n  orders: {connection: files, path: orders.parquet}\ntransforms:\n"
        "  double: {type: python, function: 'steps.a:twice', inputs: {orders: orders}, outputs: {data: doubled}}\n",
    )
    assert folder.build()["double"] == "built"
    folder.write("steps/b.py", "# a comment changes nothing\nFACTOR = 2\n")
    assert not folder.plan().work
    folder.write("steps/b.py", "FACTOR = 3\n")
    assert folder.plan().step("double").reason == "code changed"
    assert folder.build()["double"] == "built"


def test_a_python_function_may_write_several_datasets(folder: Folder) -> None:
    folder.write("steps/a.py", """\
from typing import TypedDict

import polars as pl


class Halves(TypedDict):
    cheap: pl.LazyFrame
    dear: pl.LazyFrame


def halve(orders: pl.LazyFrame, *, at: float) -> Halves:
    return {"cheap": orders.filter(pl.col("amount") < at), "dear": orders.filter(pl.col("amount") >= at)}
""")  # fmt: skip
    folder.write(
        "flows/main.yaml",
        "datasets:\n  orders: {connection: files, path: orders.parquet}\ntransforms:\n  halve:\n    type: python\n"
        "    function: steps.a:halve\n    inputs: {orders: orders}\n    outputs: {cheap: low, dear: high}\n"
        "    params: {at: 25}\n",
    )
    checked = folder.check()
    assert (checked.diagnostics, set(checked.schemas)) == ([], {"orders", "low", "high"})
    assert folder.build()["halve"] == "built"
    assert (folder.frame("low").collect().height, folder.frame("high").collect().height) == (2, 2)


def test_delta_merge(folder: Folder) -> None:
    folder.write(
        "flows/main.yaml",
        FLOW.replace("path: out/total.csv", "path: out/total\n    format: delta\n    mode: merge\n    keys: [label]"),
    )
    assert folder.build()["export"] == "built"
    pl.DataFrame({"id": [9], "kind": ["a"], "amount": [5.0]}).write_parquet(folder.root / "data/orders.parquet")
    assert folder.build()["export"] == "built"
    table = dict(pl.read_delta(str(folder.root / "data/out/total")).select("label", "amount").iter_rows())
    assert table["Apple"] == 5.0
    assert table["Bread"] == 20.0


def test_date_is_part_of_the_plan(built: Folder, tmp_path: Path) -> None:
    built.replace("flows/main.yaml", "      - join:", '      - with_columns: {day: "${run.date}"}\n      - join:')
    built.build()
    assert built.plan(day=date(2026, 12, 27)).step("label").reason == "run.date changed to 2026-12-27"


def test_a_snapshot_from_before_tables_had_this_name_is_read(built: Folder) -> None:
    store, fingerprint = built.local().store(), built.local().current()["named"]
    path = f"{store.folder('named', fingerprint)}/manifest.json"
    store.write(path, (store.read(path) or b"").replace(b'"kind":"table"', b'"kind":"dataset"'))
    assert b'"kind":"dataset"' in (store.read(path) or b"")
    manifest = store.manifest_get("named", fingerprint)
    assert manifest
    assert manifest.kind == "table"
    assert not built.plan().work


def test_a_source_that_keeps_a_snapshot_is_never_written_back(folder: Folder) -> None:
    database = folder.root / "data/crm.db"
    with sqlite3.connect(database) as people:
        people.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        people.execute("INSERT INTO people VALUES (1, 'Ada')")
    crm = f"crm: {{type: database, url: 'sqlite:///{database}'}}\n"
    folder.write("connections.yaml", f"files: {{type: local, root: data}}\n{crm}")
    folder.write("flows/main.yaml", """\
datasets:
  people: {connection: crm, table: people}
  names: {connection: crm, query: SELECT name FROM people}
  kinds: {connection: files, path: kinds.csv, stored: true}
""")  # fmt: skip
    before = {path: path.stat().st_mtime_ns for path in (database, folder.root / "data/kinds.csv")}
    assert folder.build() == dict.fromkeys(("people", "names", "kinds"), "built")
    assert before == {path: path.stat().st_mtime_ns for path in before}


def test_a_relative_sqlite_file_is_in_the_project_folder(folder: Folder) -> None:
    with sqlite3.connect(folder.root / "data/crm.db") as crm:
        crm.execute("CREATE TABLE people AS SELECT 1 AS id")
    folder.write("connections.yaml", "crm: {type: database, url: 'sqlite:///data/crm.db'}\n")
    folder.write("flows/main.yaml", "datasets:\n  people: {connection: crm, table: people}\n")
    assert folder.build() == {"people": "built"}


def test_a_broken_dataset_does_not_stop_the_check(folder: Folder) -> None:
    broken = "datasets:\n  odd: {values: {rows: 3}}\ntransforms:\n"
    reads = "  few: {type: sync, inputs: {data: odd}, outputs: {data: some}}\n"
    folder.write("flows/main.yaml", broken + reads)
    assert {item.node for item in folder.check().diagnostics} == {"odd"}
