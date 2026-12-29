"""What a trigger may name, and what it sees when it looks at data."""

import os
import sqlite3

import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.flows.check import project_check
from datenstrecke.flows.flow import Manifest
from datenstrecke.flows.loading import project_load
from datenstrecke.projects.tests.folders import MANIFEST, Folder
from datenstrecke.runs.watching import Look, watch_look

FLOW = """\
datasets:
  orders: {connection: files, path: "in/*.parquet"}
  typed: {values: {types: {id: Int64}, rows: [[1]]}}
transforms:
  keep: {type: query, inputs: {data: orders}, outputs: {data: kept}, ops: []}
"""


def problems(triggers: str) -> list[tuple[str, str, int]]:
    text = f"{MANIFEST}triggers:\n{triggers}"
    found = project_load({"datenstrecke.yaml": text, "flows/main.yaml": FLOW}).diagnostics
    return [(item.field, item.message, item.line) for item in found if item.file == "datenstrecke.yaml"]


@pytest.mark.parametrize(
    ("start", "message"),
    [
        ("", "Give one of cron, watch, after or webhook"),
        ("webhook: false,", "Give one of cron, watch, after or webhook"),
        ("cron: 0 5 * * *, webhook: true,", "Give one of cron, watch, after or webhook"),
        ("watch: {},", "Give datasets, or a connection and a query"),
        ("watch: {query: SELECT 1},", "Give datasets, or a connection and a query"),
        ("watch: {datasets: [orders], connection: crm},", "Give either datasets, or a connection and a query"),
        ("watch: {datasets: [orders], every: 30s},", "Look once a minute at most, such as 1m"),
        ("watch: {datasets: [ordres]},", "No dataset ordres. Did you mean orders?"),
        ("watch: {datasets: [kept]},", "keep writes kept. A trigger watches what the project reads"),
        ("after: nightly,", "No trigger nightly"),
        ("after: t,", "These triggers wait for each other: t → t"),
    ],
)
def test_a_trigger_that_cannot_start_is_an_error(start: str, message: str) -> None:
    [(_, found, line)] = problems(f"  t: {{{start} build: [kept]}}\n")
    assert (found, line) == (message, 4)


def test_typed_rows_change_only_by_publishing() -> None:
    [(field, message, _)] = problems("  t: {watch: {datasets: [typed]}, build: [kept]}\n")
    assert field == "triggers.t.watch.datasets.0"
    assert message.startswith("typed is part of the project")


def test_triggers_in_a_circle_are_reported_once() -> None:
    circle = "  a: {after: c, build: [kept]}\n  b: {after: a, build: [kept]}\n  c: {after: b, build: [kept]}\n"
    assert problems(f"{circle}  d: {{after: a, build: [kept]}}\n") == [
        ("triggers.a.after", "These triggers wait for each other: a → b → c → a", 4)
    ]


def test_the_four_ways_to_start_are_valid() -> None:
    triggers = """\
  nightly: {cron: 0 5 * * *, build: [kept]}
  new_orders: {watch: {datasets: [orders]}, build: [kept]}
  new_customers: {watch: {connection: crm, query: SELECT MAX(id) FROM people, every: 5m}, build: [kept]}
  report: {after: nightly, build: [kept]}
  upload: {webhook: true, build: [kept]}
"""
    assert problems(triggers) == []


@pytest.mark.parametrize(
    "rules", [{"when": ["run_failed"], "to": ["team"]}, [{"when": ["run_failed"], "to": ["team"]}]]
)
def test_one_rule_needs_no_list(rules: object) -> None:
    manifest = Manifest.model_validate({"version": 2, "project": "shop", "notify": rules})
    assert [(rule.when, rule.to) for rule in manifest.notify] == [(["run_failed"], ["team"])]
    assert Manifest.model_validate({"version": 2, "project": "shop", "notify": None}).notify == []


@pytest.fixture
def watched(folder: Folder) -> Folder:
    """A project with a trigger for files, for a Delta table, for a query, and for a table that cannot be watched."""
    (folder.root / "data/in").mkdir()
    (folder.root / "data/orders.parquet").rename(folder.root / "data/in/orders.parquet")
    with sqlite3.connect(folder.root / "data/crm.db") as crm:
        crm.execute("CREATE TABLE people (id INTEGER)")
        crm.execute("INSERT INTO people VALUES (1), (2)")
    folder.write(
        "connections.yaml",
        "files: {type: local, root: data}\ncrm: {type: database, url: 'sqlite:///data/crm.db'}\n",
    )
    folder.write(
        "flows/main.yaml",
        """\
datasets:
  orders: {connection: files, path: "in/*.parquet"}
  ledger: {connection: files, path: ledger, format: delta}
  people: {connection: crm, table: people}
""",
    )
    folder.write(
        "datenstrecke.yaml",
        f"""\
{MANIFEST}triggers:
  files: {{watch: {{datasets: [orders]}}, build: [orders]}}
  delta: {{watch: {{datasets: [ledger]}}, build: [orders]}}
  query: {{watch: {{connection: crm, query: SELECT id FROM people}}, build: [people]}}
""",
    )
    return folder


def look(folder: Folder, trigger: str) -> str:
    return found(folder, trigger).state


def found(folder: Folder, trigger: str) -> Look:
    return watch_look(folder.workspace(env="prod"), trigger)


def test_files_change_with_their_size_and_time(watched: Folder) -> None:
    first = look(watched, "files")
    assert first
    assert look(watched, "files") == first
    file = watched.root / "data/in/orders.parquet"
    os.utime(file, (1, 1))
    second = look(watched, "files")
    pl.DataFrame({"id": [5]}).write_parquet(watched.root / "data/in/more.parquet")
    third = look(watched, "files")
    assert len({first, second, third}) == 3


def test_a_missing_file_is_nothing_to_start_for(watched: Folder) -> None:
    (watched.root / "data/in/orders.parquet").unlink()
    assert look(watched, "files") == ""


def test_a_delta_table_changes_with_its_version(watched: Folder) -> None:
    assert look(watched, "delta") == ""
    path = str(watched.root / "data/ledger")
    pl.DataFrame({"id": [1]}).write_delta(path)
    first = look(watched, "delta")
    pl.DataFrame({"id": [2]}).write_delta(path, mode="append")
    assert first not in ("", look(watched, "delta"))


def test_the_result_of_a_query_is_compared_without_its_order(watched: Folder) -> None:
    first = look(watched, "query")
    watched.replace("datenstrecke.yaml", "SELECT id FROM people", "SELECT id FROM people ORDER BY id DESC")
    assert look(watched, "query") == first
    with sqlite3.connect(watched.root / "data/crm.db") as crm:
        crm.execute("INSERT INTO people VALUES (3)")
    assert look(watched, "query") != first


def test_only_plain_files_can_be_half_written(watched: Folder) -> None:
    pl.DataFrame({"id": [1]}).write_delta(str(watched.root / "data/ledger"))
    assert {name: found(watched, name).settled for name in ("files", "delta", "query")} == {
        "files": False,
        "delta": True,
        "query": True,
    }


def test_a_large_result_is_refused(watched: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("datenstrecke.runs.watching.ROWS", 1)
    with pytest.raises(DefinitionError, match="The query gives more than 1 rows"):
        look(watched, "query")


def test_the_check_knows_what_cannot_be_watched(watched: Folder) -> None:
    pl.DataFrame({"id": [1]}).write_delta(str(watched.root / "data/ledger"))
    assert watched.check().diagnostics == []
    watched.replace("datenstrecke.yaml", "[ledger]", "[people]")
    watched.replace("datenstrecke.yaml", "SELECT id FROM people", "SELECT nope FROM people")
    first, second = watched.check().diagnostics
    assert first.message == "A database does not tell when people has changed. Watch a query instead"
    assert (second.field, second.line) == ("triggers.query.watch.query", 6)
    assert "nope" in second.message


def test_a_connection_is_only_missed_in_prod(watched: Folder) -> None:
    watched.replace("connections.yaml", "crm:", "other:")
    (watched.root / "flows/main.yaml").write_text('datasets:\n  orders: {connection: files, path: "in/*.parquet"}\n')
    watched.write(
        "datenstrecke.yaml",
        f"{MANIFEST}triggers:\n  q: {{watch: {{connection: crm, query: SELECT 1}}, build: [orders]}}\n",
    )
    assert watched.check().diagnostics == []
    [missing] = project_check(watched.workspace(env="prod")).diagnostics
    assert (missing.message, missing.field) == ("Connection crm has no binding in prod", "triggers.q.watch.connection")


def test_a_trigger_without_data_is_not_looked_at(watched: Folder) -> None:
    with pytest.raises(DefinitionError, match="The trigger nope watches no data"):
        look(watched, "nope")
