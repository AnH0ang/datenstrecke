"""Databases, against a real SQLite file. The object stores share one code path with local folders."""

import polars as pl
import pytest

from datenstrecke.engine.connections.database import Database
from datenstrecke.engine.connections.formats import format_of
from datenstrecke.engine.connections.local import Local
from datenstrecke.engine.connections.place import Place
from datenstrecke.engine.errors import DefinitionError, StepError

ORDERS = pl.LazyFrame({"id": [1, 2, 3], "amount": [1.5, 2.5, None]})


@pytest.fixture
def shop(tmp_path):
    return Database(url=f"sqlite:///{tmp_path / 'shop.db'}")


def test_a_table_can_be_written_read_and_found(shop):
    shop.sink(ORDERS, Place(table="orders"))
    assert shop.scan(Place(table="orders")).filter(pl.col("id") > 1).collect().height == 2
    assert shop.scan(Place(query="SELECT SUM(amount) AS total FROM orders")).collect().item() == 4.0
    assert [entry.name for entry in shop.browse()] == ["orders"]
    assert shop.browse("other") == []


MERGE = Place(table="orders", mode="merge", keys=["id", "Line %"])


@pytest.fixture(scope="module")
def postgres():
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("postgres:18", driver=None) as container:
        yield Database(url=container.get_connection_url())


@pytest.fixture(params=["shop", "postgres"])
def database(request):
    return request.getfixturevalue(request.param)


def rows_in(database, table="orders"):
    return sorted(database.scan(Place(table=table)).collect().rows())


def test_append_adds_rows_and_replace_does_not(database):
    # The first build finds no table yet, and appends as well.
    for mode, rows in (("append", 3), ("append", 6), ("replace", 3), ("append", 6)):
        database.sink(ORDERS, Place(table="appended", mode=mode))
        assert database.scan(Place(table="appended")).collect().height == rows


def test_merge_updates_what_is_there_and_adds_the_rest(database):
    first = pl.LazyFrame({"id": [1, 1, 2], "Line %": ["a", "b", "a"], "amount": [1.5, 2.5, None], "note": ["x"] * 3})
    database.sink(first, MERGE)
    assert rows_in(database) == [(1, "a", 1.5, "x"), (1, "b", 2.5, "x"), (2, "a", None, "x")]
    # A column that the new rows lack keeps its values, and one row without a change stays.
    again = pl.LazyFrame({"amount": [9.5, 7.5], "Line %": ["b", "a"], "id": [1, 3]})
    for _ in range(2):
        database.sink(again, MERGE)
        assert rows_in(database) == [
            (1, "a", 1.5, "x"),
            (1, "b", 9.5, "x"),
            (2, "a", None, "x"),
            (3, "a", 7.5, None),
        ]
    database.sink(again.select("id", "Line %"), MERGE.model_copy(update={"table": "OnlyKeys"}))
    assert sorted(database.scan(Place(query='SELECT * FROM "OnlyKeys"')).collect().rows()) == [(1, "b"), (3, "a")]


def test_a_merge_that_fails_changes_nothing(database):
    """The update works, and then a row breaks a rule of the table."""
    schema = "id BIGINT, amount DOUBLE PRECISION CHECK (amount < 100)"
    with database.open() as connection, connection.cursor() as cursor:
        cursor.execute("DROP TABLE IF EXISTS ruled")
        cursor.execute(f"CREATE TABLE ruled ({schema})")
        connection.commit()
    place = Place(table="ruled", mode="merge", keys=["id"])
    database.sink(pl.LazyFrame({"id": [1], "amount": [1.0]}), place)
    with pytest.raises(Exception, match=r"(?i)check|constraint"):
        database.sink(pl.LazyFrame({"id": [1, 2], "amount": [2.0, 200.0]}), place)
    assert rows_in(database, "ruled") == [(1, 1.0)]


def test_a_schema_is_kept(postgres):
    with postgres.open() as connection, connection.cursor() as cursor:
        cursor.execute("CREATE SCHEMA crm")
        connection.commit()
    for amount in (1.5, 2.5):
        postgres.sink(pl.LazyFrame({"id": [1], "amount": [amount]}), Place(table="crm.sums", mode="merge", keys=["id"]))
    assert rows_in(postgres, "crm.sums") == [(1, 2.5)]
    postgres.sink(ORDERS, Place(table="crm.orders", mode="append"))
    assert len(rows_in(postgres, "crm.orders")) == 3


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ({"id": [1, 1, 1], "amount": [1, 2, 3]}, "2 rows have a key that another one has"),
        ({"id": [1, None], "amount": [1, 2]}, "id has empty values"),
        ({"nr": [1]}, "Column id not found"),
    ],
)
def test_a_merge_needs_a_key_for_each_row(shop, rows, message):
    with pytest.raises((DefinitionError, StepError), match=message):
        shop.sink(pl.LazyFrame(rows), Place(table="orders", mode="merge", keys=["id"]))
    assert shop.browse() == []


def test_what_a_database_cannot_do_is_refused(shop):
    other = Database(url="duckdb:///x.db")
    with pytest.raises(DefinitionError, match="SQLite, not into duckdb"):
        other.sink(ORDERS, Place(table="orders", mode="merge", keys=["id"]))
    with pytest.raises(DefinitionError, match="not a table name"):
        shop.scan(Place(table="orders; DROP TABLE orders"))


def test_the_password_is_part_of_the_address_only():
    lake = Database(url="postgresql://etl@db:5432/shop", password="p@ss/word")
    assert lake.address() == "postgresql://etl:p%40ss%2Fword@db:5432/shop"
    assert "p@ss" not in lake.identity()


@pytest.mark.parametrize("suffix", ["parquet", "csv", "ndjson", "arrow", "json", "xlsx", "avro"])
def test_each_row_can_name_its_file(tmp_path, suffix):
    """As a path in the connection, because the folder of prod is another one than the folder of a branch."""
    folder = Local(root=str(tmp_path))
    for day, frame in (("1", ORDERS), ("2", ORDERS.with_columns(amount=pl.lit(1)))):
        folder.sink(frame.cast({"amount": pl.Float64}), Place(path=f"days/{day}.{suffix}"))
    for path in ("days", f"days/*.{suffix}"):
        place = Place(path=path, format=format_of(f"x.{suffix}").name, file_column="file")
        found = folder.scan(place).collect()
        assert found["file"].to_list() == [f"days/1.{suffix}"] * 3 + [f"days/2.{suffix}"] * 3
        assert found.drop("file").columns == ["id", "amount"]
    assert folder.scan(Place(path=f"days/2.{suffix}", file_column="file")).collect()["file"].n_unique() == 1


def test_the_extension_of_a_file_says_what_stands_between_its_values(tmp_path):
    folder = Local(root=str(tmp_path))
    (tmp_path / "in.tsv").write_text("id\tname\n1\ta, b\n")
    for place in (Place(path="in.tsv"), Place(path="*.tsv", format="csv"), Place(path="in.tsv", file_column="file")):
        assert folder.scan(place).select("id", "name").collect().rows() == [(1, "a, b")]
    folder.sink(ORDERS, Place(path="out.TSV"))
    assert (tmp_path / "out.TSV").read_text().startswith("id\tamount\n1\t1.5\n")
    # What the options say counts more.
    folder.sink(ORDERS, Place(path="out.tsv", options={"separator": "|"}))
    assert folder.scan(Place(path="out.tsv", options={"separator": "|"})).collect().height == 3


def test_files_that_are_read_as_a_whole_can_differ_in_their_types(tmp_path):
    for name, text in (("1", '[{"a": 1}]'), ("2", '[{"a": 1.5, "b": "x"}]')):
        (tmp_path / f"{name}.json").write_text(text)
    found = Local(root=str(tmp_path)).scan(Place(path="*.json")).collect()
    assert found.to_dicts() == [{"a": 1.0, "b": None}, {"a": 1.5, "b": "x"}]


def test_a_table_that_is_a_folder_does_not_name_its_files(tmp_path):
    folder, place = Local(root=str(tmp_path)), Place(path="orders", format="delta")
    folder.sink(ORDERS, place)
    with pytest.raises(DefinitionError, match="does not say which file"):
        folder.scan(place.model_copy(update={"file_column": "file"}))
