"""Fingerprints, actions, reasons, checks and what a failure does to the nodes after it."""

from datetime import date
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.engine.check import project_check
from datenstrecke.engine.nodes.split import Split
from datenstrecke.engine.tests.conftest import Folder

FLOW = """\
nodes:
  orders: {type: source, connection: files, path: orders.parquet}
  kinds: {type: source, connection: files, path: kinds.csv}

  named:
    type: query
    input: orders
    ops:
      - join: {with: kinds, on: [kind], how: left}
    checks:
      - unique: [id]

  total:
    type: sql
    inputs: {n: named}
    query: SELECT label, SUM(amount) AS amount FROM n GROUP BY label

  out:
    type: sink
    input: total
    connection: files
    path: out/total.csv
"""


@pytest.fixture
def built(shop: Folder) -> Folder:
    shop.write("flows/main.yaml", FLOW)
    assert shop.build() == {
        "orders": "inlined", "kinds": "inlined", "named": "built", "total": "built", "out": "built",
    }  # fmt: skip
    return shop


def test_a_second_plan_builds_nothing(built: Folder) -> None:
    assert not built.plan().work
    assert set(built.actions().values()) == {"inline", "reuse"}


def test_sink_wrote_the_file(built: Folder) -> None:
    assert pl.read_csv(built.root / "data/out/total.csv").height == 3


def test_a_description_rebuilds_nothing(built: Folder) -> None:
    built.replace("flows/main.yaml", "  named:\n", "  named:\n    description: With labels\n")
    assert not built.plan().work


def test_a_changed_definition_rebuilds_what_follows(built: Folder) -> None:
    built.replace("flows/main.yaml", "how: left", "how: inner")
    reasons = {step.node: step.reason for step in built.plan().work}
    assert reasons == {
        "named": "definition changed", "total": "upstream rebuilt: named", "out": "upstream rebuilt: total",
    }  # fmt: skip


def test_a_changed_source_is_noticed(built: Folder) -> None:
    pl.DataFrame({"kind": ["a"], "label": ["Ananas"]}).write_csv(built.root / "data/kinds.csv")
    assert built.plan().step("named").reason == "upstream changed: kinds"


def test_a_new_check_runs_without_a_rebuild(built: Folder) -> None:
    built.replace("flows/main.yaml", "- unique: [id]", "- unique: [id]\n      - not_null: [label]")
    step = built.plan().step("named")
    assert (step.action, step.reason) == ("reuse", "1 check to run")
    assert built.build() == {
        "orders": "inlined", "kinds": "inlined", "named": "failed", "total": "skipped", "out": "skipped",
    }  # fmt: skip


def test_a_failed_check_keeps_the_old_snapshot(built: Folder) -> None:
    before = built.local().current()["named"]
    built.replace("flows/main.yaml", "how: left}", "how: left}\n      - limit: 2")
    built.replace("flows/main.yaml", "- unique: [id]", "- row_count: {min: 3}")
    assert built.build(["named"])["named"] == "failed"
    assert built.local().current()["named"] == before
    # The snapshot exists, so the next build does not compute it again. The check still stands in the way.
    assert built.actions(["named"])["named"] == "reuse"
    assert built.build(["named"])["named"] == "failed"


def test_a_warning_does_not_block(built: Folder) -> None:
    built.replace("flows/main.yaml", "- unique: [id]", "- row_count: {min: 99}\n        severity: warn")
    assert built.build()["named"] == "reused"
    assert not built.plan().work


def test_another_environment_reuses_every_snapshot(built: Folder) -> None:
    assert set(built.build(env="prod").values()) == {"inlined", "reused"}
    assert built.local("prod").current() == built.local().current()


def test_force_builds_the_target_only(built: Folder) -> None:
    assert built.actions(["total"], force=True) == {
        "orders": "inline", "kinds": "inline", "named": "reuse", "total": "build",
    }  # fmt: skip


def test_independent_branches_continue(shop: Folder) -> None:
    shop.write("flows/main.yaml", FLOW.replace("SELECT label", "SELECT nope") + "\n  other:\n    type: query\n"
               "    input: orders\n    ops:\n      - limit: 1\n")  # fmt: skip
    statuses = shop.build()
    assert (statuses["total"], statuses["out"], statuses["other"]) == ("failed", "skipped", "built")


def test_static_check_reads_no_rows(built: Folder) -> None:
    built.replace("flows/main.yaml", "SUM(amount)", "SUM(amuont)")
    checked = project_check(built.project(), built.context())
    assert [(item.node, item.field, item.line, item.message) for item in checked.diagnostics] == [
        ("total", "query", 16, "Column amuont not found. Did you mean amount?")
    ]
    assert checked.schemas["named"][""] == {"id": "Int64", "kind": "String", "amount": "Float64", "label": "String"}


def test_static_check_finds_a_type_error(shop: Folder) -> None:
    shop.write("flows/main.yaml", FLOW.replace("- unique: [id]", "- expr: kind > 3"))
    found = project_check(shop.project(), shop.context()).diagnostics
    assert [(item.node, item.field) for item in found] == [("named", "checks.0.expr")]


def test_missing_binding_warns_at_a_sink(shop: Folder) -> None:
    shop.write(
        "flows/main.yaml", FLOW.replace("    connection: files\n    path: out", "    connection: dwh\n    path: out")
    )
    found = project_check(shop.project(), shop.context()).diagnostics
    assert [(item.severity, item.code) for item in found] == [("warning", "no_binding")]


def test_paths_stay_inside_the_connection(shop: Folder) -> None:
    shop.write("flows/main.yaml", "nodes:\n  x: {type: source, connection: files, path: ../../etc/passwd}\n")
    assert "must stay inside" in project_check(shop.project(), shop.context()).diagnostics[0].message


def test_the_split_never_changes() -> None:
    """Golden values. If this fails, every train and test part of every project would move."""
    node = Split(input="x", into={"train": 0.8, "test": 0.2}, by=["id"], seed=7)
    places = node.places(pl.DataFrame({"id": ["1", "2", None]}).to_struct("k"))
    assert [round(place, 6) for place in places] == GOLDEN
    frame = pl.LazyFrame({"id": list(range(10_000))})
    parts = node.compile({"self": frame}, None)  # type: ignore[arg-type]
    train, test = parts["train"].collect(), parts["test"].collect()
    assert train.height + test.height == 10_000
    assert abs(train.height - 8_000) < 150


GOLDEN = [0.883918, 0.015951, 0.292856]


def test_python_code_changes_rebuild(shop: Folder) -> None:
    shop.write("steps/a.py", "import polars as pl\nfrom steps.b import FACTOR\n\n\ndef twice(orders: pl.LazyFrame) "
               "-> pl.LazyFrame:\n    return orders.with_columns(pl.col('amount') * FACTOR)\n")  # fmt: skip
    shop.write("steps/b.py", "FACTOR = 2\n")
    shop.write(
        "flows/main.yaml",
        "nodes:\n  orders: {type: source, connection: files, path: orders.parquet}\n"
        "  doubled: {type: python, function: 'steps.a:twice', inputs: {orders: orders}}\n",
    )
    assert shop.build()["doubled"] == "built"
    shop.write("steps/b.py", "# a comment changes nothing\nFACTOR = 2\n")
    assert not shop.plan().work
    shop.write("steps/b.py", "FACTOR = 3\n")
    assert shop.plan().step("doubled").reason == "code changed"
    assert shop.build()["doubled"] == "built"


def test_delta_merge(shop: Folder) -> None:
    shop.write(
        "flows/main.yaml",
        FLOW.replace("path: out/total.csv", "path: out/total\n    format: delta\n    mode: merge\n    keys: [label]"),
    )
    assert shop.build()["out"] == "built"
    pl.DataFrame({"id": [9], "kind": ["a"], "amount": [5.0]}).write_parquet(shop.root / "data/orders.parquet")
    assert shop.build()["out"] == "built"
    table = dict(pl.read_delta(str(shop.root / "data/out/total")).select("label", "amount").iter_rows())
    assert table["Apple"] == 5.0
    assert table["Bread"] == 20.0


def test_date_is_part_of_the_plan(built: Folder, tmp_path: Path) -> None:
    built.replace("flows/main.yaml", "      - join:", '      - with_columns: {day: "${run.date}"}\n      - join:')
    built.build()
    assert built.plan(day=date(2026, 12, 27)).step("named").reason == "run.date changed to 2026-12-27"
