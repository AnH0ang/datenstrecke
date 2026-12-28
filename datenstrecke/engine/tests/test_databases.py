"""The databases with a driver of their own, without a server. `test_servers.py` asks real ones."""

import json
import ssl
from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import polars as pl
import pytest
from sqlalchemy import Column, MetaData, Table
from sqlalchemy.dialects import registry
from sqlalchemy.schema import CreateTable

from datenstrecke.engine.connections import BaseConnection, Place
from datenstrecke.engine.connections.bigquery import BigQuery
from datenstrecke.engine.connections.column_types import column_type
from datenstrecke.engine.connections.databricks import Databricks
from datenstrecke.engine.connections.mysql import MySql
from datenstrecke.engine.connections.snowflake import Snowflake
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.schemas import schema_of

SERVER = {"host": "db.example.com", "user": "etl", "password": "hush"}
GIVEN: dict[str, dict[str, Any]] = {
    "mysql": {**SERVER, "database": "shop"},
    "sqlserver": {**SERVER, "database": "shop"},
    "oracle": {**SERVER, "service_name": "FREEPDB1"},
    "snowflake": {"account": "acme-one", "database": "SHOP", "user": "etl", "password": "hush"},
    "bigquery": {"project": "acme", "service_account_key": '{"key": "hush"}'},
    "databricks": {"host": "dbc.example.com", "http_path": "/sql/1", "catalog": "main", "token": "hush"},
    "iceberg": {"uri": "https://catalog.example.com", "credential": "id:hush", "secret_access_key": "hush"},
}
ORDERS = pl.LazyFrame({"id": [1, 2], "Total amount": [1.5, None]})


@pytest.mark.parametrize("name", GIVEN)
def test_no_secret_is_in_the_identity_or_open_in_the_schema(name):
    connection = BaseConnection.parse({"type": name, **GIVEN[name]})
    assert "hush" not in connection.identity()
    shape = schema_of("connection")["$defs"][type(connection).__name__]["properties"]
    assert {field for field, value in GIVEN[name].items() if "hush" in value} <= set(connection.secrets)
    assert all(shape[secret]["writeOnly"] for secret in connection.secrets)


@pytest.mark.parametrize("name", [name for name in GIVEN if name != "iceberg"])
def test_what_no_database_can_do_is_refused(name, monkeypatch):
    connection = BaseConnection.parse({"type": name, **GIVEN[name]})
    for table in ("shop.orders; DROP TABLE orders", "shop.orders WHERE 1=1", "", None):
        with pytest.raises(DefinitionError, match="not a table name"):
            connection.scan(Place(table=table))
    monkeypatch.setattr(type(connection), "module", "no_such_driver")
    with pytest.raises(DefinitionError, match=f"needs {type(connection).package.split('[')[0]}"):
        connection.scan(Place(table="shop.orders"))


def test_a_table_of_another_project_is_found_in_bigquery():
    connection = BaseConnection.parse({"type": "bigquery", **GIVEN["bigquery"]})
    assert connection.table(Place(table="bigquery-public-data.samples.shakespeare"))
    with pytest.raises(DefinitionError, match="not a table name"):
        connection.table(Place(table="orders"))


@pytest.mark.parametrize(
    ("dialect", "types"),
    [
        ("mysql", ["BIGINT", "INTEGER", "NUMERIC(20, 0)", "NUMERIC(12, 2)", "LONGTEXT", "DATETIME(6)", "LONGBLOB"]),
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
def test_a_column_loses_nothing(dialect, types):
    schema = {
        "a": pl.Int64,
        "b": pl.Int16,
        "c": pl.UInt64,
        "d": pl.Decimal(12, 2),
        "e": pl.Categorical,
        "f": pl.Datetime("us"),
        "g": pl.Binary,
    }
    table = Table(
        "t", MetaData(), *(Column(values.name, column_type(values)) for values in pl.DataFrame(schema=schema))
    )
    lines = str(CreateTable(table).compile(dialect=registry.load(dialect)())).splitlines()
    found = [line.strip(" ,\t").split(" ", 1)[1] for line in lines if line.startswith("\t")]
    assert [text.removesuffix(" NULL") for text in found] == types


def test_long_text_is_a_large_object_in_oracle_and_a_list_is_refused():
    text = column_type(pl.Series("text", ["ü" * 2001]))
    assert "CLOB" in str(text.compile(dialect=registry.load("oracle")()))
    with pytest.raises(DefinitionError, match="tags, which is List"):
        column_type(pl.Series("tags", [["a"]]))


def test_encryption_of_mysql():
    modes = {mode: MySql(**GIVEN["mysql"], encryption=mode).encrypted() for mode in ("required", "verified")}
    assert MySql(**GIVEN["mysql"]).encrypted() is None
    assert modes["required"] is not None
    assert modes["required"].verify_mode == ssl.CERT_NONE
    assert modes["verified"] is not None
    assert modes["verified"].verify_mode == ssl.CERT_REQUIRED


def test_snowflake_signs_in_with_a_key_or_a_password(monkeypatch):
    monkeypatch.setattr(Snowflake, "driver", lambda self: SimpleNamespace(connect=lambda db_kwargs: db_kwargs))
    given = GIVEN["snowflake"]
    assert "adbc.snowflake.sql.auth_type" not in Snowflake(**given).connect()
    key = Snowflake(**{**given, "password": ""}, private_key="PEM").connect()
    assert key["adbc.snowflake.sql.auth_type"] == "auth_jwt"
    assert "password" not in key


def test_snowflake_gets_names_that_need_no_quotes(monkeypatch):
    written: list[Any] = []
    monkeypatch.setattr(Snowflake, "connect", lambda self: nullcontext("open"))
    monkeypatch.setattr(
        pl.DataFrame,
        "write_database",
        lambda self, table, *_, **options: written.append((table, self.columns, options)),
    )
    Snowflake(**GIVEN["snowflake"]).sink(ORDERS, Place(table="public.orders", mode="append"))
    assert written == [("PUBLIC.ORDERS", ["ID", "Total amount"], {"if_table_exists": "append", "engine": "adbc"})]


def test_bigquery_loads_a_file(monkeypatch):
    jobs: list[Any] = []

    def load(file: Any, table: str, *, rewind: bool, job_config: Any) -> Any:
        file.seek(0)
        jobs.append((table, job_config.write_disposition, pl.read_parquet(file).height, rewind))
        return SimpleNamespace(result=lambda: None)

    monkeypatch.setattr(BigQuery, "client", lambda self: SimpleNamespace(load_table_from_file=load))
    for mode in ("replace", "append"):
        BigQuery(**GIVEN["bigquery"]).sink(ORDERS, Place(table="shop.orders", mode=mode))
    assert jobs == [("shop.orders", "WRITE_TRUNCATE", 2, True), ("shop.orders", "WRITE_APPEND", 2, True)]


MERGE = Place(table="shop.orders", mode="merge", keys=["id"])


def test_snowflake_merges_in_one_statement(monkeypatch):
    done: list[Any] = []
    cursor = SimpleNamespace(execute=done.append)
    session = SimpleNamespace(cursor=lambda: nullcontext(cursor), commit=lambda: done.append("commit"))
    monkeypatch.setattr(Snowflake, "connect", lambda self: nullcontext(session))
    monkeypatch.setattr(
        pl.DataFrame, "write_database", lambda self, table, *_, **options: done.append((table, self.height))
    )
    Snowflake(**GIVEN["snowflake"]).sink(ORDERS, MERGE)
    assert done == [
        ("SHOP.ORDERS", 0),
        'CREATE TEMPORARY TABLE DATENSTRECKE_ROWS AS SELECT "ID", "Total amount" FROM SHOP.ORDERS LIMIT 0',
        ("DATENSTRECKE_ROWS", 2),
        'MERGE INTO SHOP.ORDERS t USING DATENSTRECKE_ROWS s ON (t."ID" = s."ID") '
        'WHEN MATCHED THEN UPDATE SET "Total amount" = s."Total amount" '
        'WHEN NOT MATCHED THEN INSERT ("ID", "Total amount") VALUES (s."ID", s."Total amount")',
        "commit",
    ]


@pytest.mark.parametrize("there", [True, False])
def test_bigquery_merges_in_one_statement(monkeypatch, there):
    """The rows wait in a table beside it, which is deleted also when the merge fails."""
    from google.api_core.exceptions import NotFound

    done: list[Any] = []

    def get(table: str) -> None:
        if not there:
            raise NotFound(table)

    def query(statement: str) -> None:
        done.append(statement)
        raise ValueError("no")

    client = SimpleNamespace(
        get_table=get, query=query, delete_table=lambda table, *, not_found_ok: done.append(("delete", table))
    )
    monkeypatch.setattr(BigQuery, "client", lambda self: client)
    monkeypatch.setattr(BigQuery, "write", lambda self, frame, table, mode: done.append((table, frame.height, mode)))
    with nullcontext() if not there else pytest.raises(ValueError, match="no"):
        BigQuery(**GIVEN["bigquery"]).sink(ORDERS, MERGE)
    if not there:
        assert done == [("shop.orders", 2, "append")]
        return
    (stage, rows, mode), merge, deleted = done
    assert (stage.startswith("shop.datenstrecke_rows_"), rows, mode, deleted) == (True, 2, "replace", ("delete", stage))
    assert merge.startswith(f"MERGE INTO `shop.orders` t USING `{stage}` s ON (t.`id` = s.`id`) WHEN MATCHED")


def test_bigquery_reads_the_key(monkeypatch):
    from google.cloud.bigquery import Client

    seen: list[Any] = []
    monkeypatch.setattr(Client, "from_service_account_info", lambda info, **place: seen.append((info, place)))
    BigQuery(**GIVEN["bigquery"], location="EU").client()
    assert seen == [(json.loads('{"key": "hush"}'), {"project": "acme", "location": "EU"})]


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


def test_databricks_takes_the_rows_from_a_volume_and_leaves_no_file(monkeypatch):
    volume = Databricks(**GIVEN["databricks"], volume="main.default.staging")
    columns = "SELECT `id`, `Total amount`"
    for mode, expected in (
        ("replace", [f"CREATE OR REPLACE TABLE shop.orders AS {columns}"]),
        (
            "append",
            [f"CREATE TABLE IF NOT EXISTS shop.orders AS {columns}", f"INSERT INTO shop.orders BY NAME {columns}"],
        ),
    ):
        done = Statements()
        monkeypatch.setattr(Databricks, "connect", lambda self, done=done: done)
        volume.sink(ORDERS, Place(table="shop.orders", mode=mode))
        assert done.asked == ["PUT", *expected, "REMOVE"]
    broken = Statements("CREATE")
    monkeypatch.setattr(Databricks, "connect", lambda self: broken)
    with pytest.raises(ValueError, match="no"):
        volume.sink(ORDERS, Place(table="shop.orders"))
    assert broken.asked[-1] == "REMOVE"


def test_databricks_does_not_merge():
    with pytest.raises(DefinitionError, match="databricks connection can be replaced or appended to, not merged"):
        Databricks(**GIVEN["databricks"]).sink(ORDERS, Place(table="shop.orders", mode="merge", keys=["id"]))


def test_databricks_needs_a_volume_to_write():
    with pytest.raises(DefinitionError, match="Name a volume"):
        Databricks(**GIVEN["databricks"]).sink(ORDERS, Place(table="shop.orders"))
    with pytest.raises(ValueError, match="volume"):
        Databricks(**GIVEN["databricks"], volume="main.default.x'; DROP TABLE y")
