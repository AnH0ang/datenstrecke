"""Databases, against a real SQLite file. The object stores share one code path with local folders."""

import polars as pl
import pytest

from datenstrecke.engine.connections.database import Database
from datenstrecke.engine.connections.formats import format_of
from datenstrecke.engine.connections.local import Local
from datenstrecke.engine.connections.place import Place
from datenstrecke.engine.errors import DefinitionError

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


def test_append_adds_rows_and_replace_does_not(shop):
    for mode, rows in (("replace", 3), ("append", 6), ("replace", 3)):
        shop.sink(ORDERS, Place(table="orders", mode=mode))
        assert shop.scan(Place(table="orders")).collect().height == rows


def test_what_a_database_cannot_do_is_refused(shop):
    with pytest.raises(DefinitionError, match="not merged"):
        shop.sink(ORDERS, Place(table="orders", mode="merge"))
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
