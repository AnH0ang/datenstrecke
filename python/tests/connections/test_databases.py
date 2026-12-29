"""The databases with a driver for Python only. No server is needed."""

import json
from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import polars as pl
import pytest
from sqlalchemy import Column, MetaData, Table
from sqlalchemy.dialects import registry
from sqlalchemy.schema import CreateTable

from datenstrecke.connections import BaseConnection, Place
from datenstrecke.connections.bigquery import BigQuery
from datenstrecke.connections.column_types import column_type
from datenstrecke.connections.databricks import Databricks
from datenstrecke.connections.oracle import Oracle
from datenstrecke.connections.snowflake import Snowflake
from datenstrecke.connections.sqlserver import SqlServer
from datenstrecke.errors import DefinitionError
from tests.conftest import Folder

SERVER = {"host": "db.example.com", "user": "etl", "password": "hush"}
GIVEN: dict[str, dict[str, Any]] = {
    "sqlserver": {**SERVER, "database": "shop"},
    "oracle": {**SERVER, "service_name": "FREEPDB1"},
    "snowflake": {"account": "acme-one", "database": "SHOP", "user": "etl", "password": "hush"},
    "bigquery": {"project": "acme", "service_account_key": '{"key": "hush"}'},
    "databricks": {"host": "dbc.example.com", "http_path": "/sql/1", "catalog": "main", "token": "hush"},
}
ORDERS = pl.LazyFrame({"id": [1, 2], "Total amount": [1.5, None]})


@pytest.mark.parametrize("name", GIVEN)
def test_what_no_database_can_do_is_refused(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    connection = BaseConnection.parse({"type": name, **GIVEN[name]})
    with pytest.raises(DefinitionError, match="not merged"):
        connection.sink(ORDERS, Place(table="shop.orders", mode="merge", keys=["id"]))
    for table in ("shop.orders; DROP TABLE orders", "shop.orders WHERE 1=1", "", None):
        with pytest.raises(DefinitionError, match="not a table name"):
            connection.scan(Place(table=table))
    assert connection.state(Place(table="shop.orders")) == ""
    monkeypatch.setattr(type(connection), "module", "no_such_driver")
    with pytest.raises(DefinitionError, match=f"needs {type(connection).package.split('[')[0]}"):
        connection.scan(Place(table="shop.orders"))


def test_a_table_of_another_project_is_found_in_bigquery() -> None:
    connection = BigQuery(**GIVEN["bigquery"])
    assert connection.table(Place(table="bigquery-public-data.samples.shakespeare"))
    with pytest.raises(DefinitionError, match="not a table name"):
        connection.table(Place(table="orders"))


@pytest.mark.parametrize(
    ("dialect", "types"),
    [
        (
            "mssql",
            [
                "BIGINT",
                "INTEGER",
                "NUMERIC(20, 0)",
                "NUMERIC(12, 2)",
                "NVARCHAR(max)",
                "DATETIME2(6)",
                "VARBINARY(max)",
            ],
        ),
        (
            "oracle",
            [
                "NUMBER(19)",
                "NUMBER(10)",
                "NUMERIC(20, 0)",
                "NUMERIC(12, 2)",
                "VARCHAR2(4000 CHAR)",
                "TIMESTAMP",
                "BLOB",
            ],
        ),
    ],
)
def test_a_column_loses_nothing(dialect: str, types: list[str]) -> None:
    schema = {
        "a": pl.Int64,
        "b": pl.Int16,
        "c": pl.UInt64,
        "d": pl.Decimal(12, 2),
        "e": pl.Categorical,
        "f": pl.Datetime("us"),
        "g": pl.Binary,
    }
    columns = [Column(values.name, column_type(values)) for values in pl.DataFrame(schema=schema)]
    text = str(CreateTable(Table("t", MetaData(), *columns)).compile(dialect=registry.load(dialect)()))
    found = [line.strip(" ,\t").split(" ", 1)[1] for line in text.splitlines() if line.startswith("\t")]
    assert [kind.removesuffix(" NULL") for kind in found] == types


def test_long_text_is_a_large_object_in_oracle_and_a_list_is_refused() -> None:
    text = column_type(pl.Series("text", ["ü" * 2001]))
    assert "CLOB" in str(text.compile(dialect=registry.load("oracle")()))
    with pytest.raises(DefinitionError, match="tags, which is List"):
        column_type(pl.Series("tags", [["a"]]))


def test_oracle_and_sql_server_connect_with_encryption(monkeypatch: pytest.MonkeyPatch) -> None:
    session = SimpleNamespace(execute=lambda statement: None)
    asked: list[dict[str, Any]] = []

    def connect(**options: Any) -> Any:
        asked.append(options)
        return SimpleNamespace(cursor=lambda: session)

    for kind in (Oracle, SqlServer):
        monkeypatch.setattr(kind, "driver", lambda self: SimpleNamespace(connect=connect))
    Oracle(**GIVEN["oracle"]).connect()
    Oracle(**GIVEN["oracle"], encryption="verified").connect()
    SqlServer(**GIVEN["sqlserver"]).connect()
    SqlServer(**GIVEN["sqlserver"], encryption="required").connect()
    assert [options.get("protocol") for options in asked[:2]] == ["tcp", "tcps"]
    assert [options.get("encryption") for options in asked[2:]] == [None, "require"]


def test_snowflake_signs_in_with_a_key_or_a_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Snowflake, "driver", lambda self: SimpleNamespace(connect=lambda db_kwargs: db_kwargs))
    given = GIVEN["snowflake"]
    assert "adbc.snowflake.sql.auth_type" not in Snowflake(**given).connect()
    key = Snowflake(**{**given, "password": ""}, private_key="PEM").connect()
    assert key["adbc.snowflake.sql.auth_type"] == "auth_jwt"
    assert "password" not in key


def test_snowflake_gets_names_that_need_no_quotes(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[Any] = []

    def write(self: pl.DataFrame, table: str, *_: Any, **options: Any) -> None:
        written.append((table, self.columns, options))

    monkeypatch.setattr(Snowflake, "connect", lambda self: nullcontext("open"))
    monkeypatch.setattr(pl.DataFrame, "write_database", write)
    Snowflake(**GIVEN["snowflake"]).sink(ORDERS, Place(table="public.orders", mode="append"))
    assert written == [("PUBLIC.ORDERS", ["ID", "Total amount"], {"if_table_exists": "append", "engine": "adbc"})]


def test_bigquery_loads_a_file(monkeypatch: pytest.MonkeyPatch) -> None:
    jobs: list[Any] = []

    def load(file: Any, table: str, *, rewind: bool, job_config: Any) -> Any:
        file.seek(0)
        jobs.append((table, job_config.write_disposition, pl.read_parquet(file).height, rewind))
        return SimpleNamespace(result=lambda: None)

    monkeypatch.setattr(BigQuery, "client", lambda self: SimpleNamespace(load_table_from_file=load))
    for mode in ("replace", "append"):
        BigQuery(**GIVEN["bigquery"]).sink(ORDERS, Place(table="shop.orders", mode=mode))
    assert jobs == [("shop.orders", "WRITE_TRUNCATE", 2, True), ("shop.orders", "WRITE_APPEND", 2, True)]


def test_bigquery_reads_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from google.cloud.bigquery import Client

    seen: list[Any] = []
    monkeypatch.setattr(Client, "from_service_account_info", lambda info, **place: seen.append((info, place)))
    BigQuery(**GIVEN["bigquery"], location="EU").client()
    assert seen == [(json.loads('{"key": "hush"}'), {"project": "acme", "location": "EU"})]


def test_bigquery_lists_the_tables_of_every_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    table = SimpleNamespace(dataset_id="shop", table_id="orders")
    client = SimpleNamespace(list_datasets=lambda: [SimpleNamespace(reference="shop")], list_tables=lambda _: [table])
    monkeypatch.setattr(BigQuery, "client", lambda self: client)
    assert [entry.name for entry in BigQuery(**GIVEN["bigquery"]).browse("shop")] == ["shop.orders"]
    assert BigQuery(**GIVEN["bigquery"]).browse("crm") == []


class Statements:
    """A connection to Databricks that only remembers what it was asked."""

    def __init__(self, broken: str = "") -> None:
        self.asked: list[str] = []
        self.broken = broken

    def __enter__(self) -> "Statements":
        return self

    def __exit__(self, *_: Any) -> None: ...

    def cursor(self) -> "Statements":
        return self

    def execute(self, statement: str, input_stream: Any = None) -> None:
        self.asked.append(statement.split(" FROM ")[0].split(" INTO '")[0].split(" '")[0])
        if self.broken and statement.startswith(self.broken):
            raise ValueError("no")


def test_databricks_takes_the_rows_from_a_volume_and_leaves_no_file(monkeypatch: pytest.MonkeyPatch) -> None:
    volume = Databricks(**GIVEN["databricks"], volume="main.default.staging")
    columns = "SELECT `id`, `Total amount`"
    created = f"CREATE TABLE IF NOT EXISTS shop.orders AS {columns}"
    for mode, expected in {
        "replace": [f"CREATE OR REPLACE TABLE shop.orders AS {columns}"],
        "append": [created, f"INSERT INTO shop.orders BY NAME {columns}"],
    }.items():
        done = Statements()
        monkeypatch.setattr(Databricks, "connect", lambda self, done=done: done)
        volume.sink(ORDERS, Place(table="shop.orders", mode=mode))  # type: ignore[arg-type]
        assert done.asked == ["PUT", *expected, "REMOVE"]
    broken = Statements("CREATE")
    monkeypatch.setattr(Databricks, "connect", lambda self: broken)
    with pytest.raises(ValueError, match="no"):
        volume.sink(ORDERS, Place(table="shop.orders"))
    assert broken.asked[-1] == "REMOVE"


def test_databricks_needs_a_volume_to_write() -> None:
    with pytest.raises(DefinitionError, match="Name a volume"):
        Databricks(**GIVEN["databricks"]).sink(ORDERS, Place(table="shop.orders"))


def test_no_statement_gets_in_through_the_name_of_a_volume(shop: Folder) -> None:
    given = {**GIVEN["databricks"], "volume": "main.default.x'; DROP TABLE y", "type": "databricks"}
    shop.write("connections.yaml", json.dumps({"bricks": given}))
    assert "bricks: volume does not take" in shop.run("check").stderr


@pytest.mark.parametrize(
    "place", ["{connection: files, path: out.xlsx, format: excel}", "{connection: db, table: out}"]
)
def test_a_column_with_one_value_is_written_as_it_is(shop: Folder, place: str) -> None:
    """Polars keeps such a column in another way, and its cells are of other kinds."""
    shop.write(
        "connections.yaml",
        f"files: {{type: local, root: data}}\ndb: {{type: database, url: 'sqlite:///{shop.root}/s.db'}}\n",
    )
    shop.write("flows/main.yaml", f"""\
datasets:
  orders: {{connection: files, path: orders.parquet}}
  there: {place}
transforms:
  mark:
    type: query
    inputs: {{data: orders}}
    outputs: {{data: there}}
    ops: [{{with_columns: {{shop: "'Berlin'", day: "DATE '2026-01-02'"}}}}, {{select: [id, shop, day]}}]
""")  # fmt: skip
    assert shop.statuses()["mark"] == "built", shop.problems()
    shop.write("flows/main.yaml", f"datasets:\n  there: {place}\ntransforms:\n"
               "  copy: {type: limit, inputs: {data: there}, outputs: {data: copied}, rows: 9}\n")  # fmt: skip
    assert shop.statuses()["copy"] == "built", shop.problems()
    assert {
        str(row) for row in shop.frame("copied").select("shop", pl.col("day").cast(pl.String).str.head(10)).rows()
    } == {"('Berlin', '2026-01-02')"}
