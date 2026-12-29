"""The databases that the engine talks to itself, as real servers. They are left out unless they are asked for:
`just test-python -m servers`."""

import json
from collections.abc import Generator
from typing import Any

import polars as pl
import pytest

from tests.conftest import Folder
from tests.connections.servers import FRAME, started, values, wait

pytestmark = pytest.mark.servers


class Database:
    """A server, and a project that writes to it and reads from it."""

    def __init__(self, folder: Folder, connection: dict[str, Any]) -> None:
        self.folder, self.connection = folder, connection

    def bind(self, **changed: Any) -> None:
        files = {"type": "local", "root": "data"}
        self.folder.write("connections.yaml", json.dumps({"files": files, "db": {**self.connection, **changed}}))

    def write(self, frame: pl.DataFrame, table: str, mode: str = "replace") -> dict[str, Any]:
        frame.write_parquet(self.folder.root / "data/given.parquet")
        datasets = {
            "given": {"connection": "files", "path": "given.parquet"},
            "there": {"connection": "db", "table": table, "mode": mode},
        }
        sync = {"type": "sync", "inputs": {"data": "given"}, "outputs": {"data": "there"}}
        self.folder.write("flows/main.yaml", json.dumps({"datasets": datasets, "transforms": {"publish": sync}}))
        return self.folder.build(force=True)["publish"]

    def read(self, **place: str) -> dict[str, Any]:
        datasets = {"there": {"connection": "db", **place}}
        copy = {"type": "limit", "inputs": {"data": "there"}, "outputs": {"data": "copy"}, "rows": 100}
        self.folder.write("flows/main.yaml", json.dumps({"datasets": datasets, "transforms": {"fetch": copy}}))
        results = self.folder.build(force=True)
        # What cannot be read fails there, and the transform is only left out.
        return results.get("there", results["fetch"]) if results["fetch"]["status"] == "skipped" else results["fetch"]

    def rows(self, **place: str) -> pl.DataFrame:
        assert self.read(**place)["status"] == "built", self.folder.problems()
        return self.folder.frame("copy")


@pytest.fixture(
    scope="module",
    params=[
        pytest.param(name, marks=pytest.mark.xdist_group(f"server-{name}")) for name in ("mysql", "mariadb", "postgres")
    ],
)
def server(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Generator[Database]:
    with started(request.param) as connection:
        folder = Folder(tmp_path_factory.mktemp(request.param) / "shop")
        folder.write("datenstrecke.yaml", "version: 2\nproject: shop\n")
        (folder.root / "data").mkdir()
        database = Database(folder, connection)
        database.bind()

        def ready() -> None:
            assert database.read(query="SELECT 1 AS one")["status"] == "built"

        wait(ready)
        yield database


def test_every_type_survives_each_mode(server: Database) -> None:
    for mode, times in (("replace", 1), ("append", 2), ("replace", 1)):
        written = server.write(FRAME, "round_trip", mode)
        assert written["status"] == "built", written
        found = server.rows(table="round_trip")
        assert found.height == times * 3
    expected = FRAME.with_columns(pl.col("ratio").fill_nan(None))
    assert values(found.sort("id")) == values(expected)


@pytest.mark.parametrize("table", ["order", "Orders"])
def test_any_name_of_a_table_leads_back_to_it(server: Database, table: str) -> None:
    server.write(FRAME.select("id"), table)
    assert server.rows(table=table).height == 3


def test_columns_are_matched_by_name_and_filters_run_there(server: Database) -> None:
    server.write(pl.DataFrame({"a": [1], "b": ["x"], "c": [1.5]}), "ordered")
    server.write(pl.DataFrame({"c": [2.5], "a": [2]}), "ordered", "append")
    assert sorted(server.rows(table="ordered").rows()) == [(1, "x", 1.5), (2, None, 2.5)]
    assert server.rows(query="SELECT a FROM ordered WHERE c > 2").height == 1
    failed = server.write(pl.DataFrame({"missing": ["a value of a row"]}), "ordered", "append")
    assert failed["status"] == "failed"
    assert "missing" in failed["error"]
    assert "a value of a row" not in failed["error"]


def test_a_wrong_password_is_told_and_not_shown(server: Database) -> None:
    server.bind(password="wrong-secret")
    failed = server.read(query="SELECT 1 AS one")
    server.bind()
    assert failed["status"] == "failed"
    assert any(word in failed["error"].lower() for word in ("denied", "failed"))
    assert "wrong-secret" not in failed["error"]


def test_mysql_encrypts_when_the_server_can(server: Database) -> None:
    if server.connection["type"] != "mysql":
        pytest.skip("Only MySQL has this setting")
    cipher = "SELECT VARIABLE_VALUE AS cipher FROM {}.session_status WHERE VARIABLE_NAME = 'SSL_CIPHER'"
    here = "performance_schema" if server.folder.root.parent.name.startswith("mysql") else "information_schema"
    encrypted = server.rows(query=cipher.format(here))["cipher"].to_list() != [""]
    assert encrypted == (here == "performance_schema")
    server.bind(encryption="required")
    asked = server.read(query="SELECT 1 AS one")
    server.bind()
    assert asked["status"] == ("built" if encrypted else "failed"), asked
