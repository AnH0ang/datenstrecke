"""Databases, against a real SQLite file. The object stores share one code path with local folders."""

import polars as pl
import pytest

from datenstrecke.engine.connections.base import Target
from datenstrecke.engine.connections.database import Database
from datenstrecke.engine.errors import DefinitionError

ORDERS = pl.LazyFrame({"id": [1, 2, 3], "amount": [1.5, 2.5, None]})


@pytest.fixture
def shop(tmp_path):
    return Database(url=f"sqlite:///{tmp_path / 'shop.db'}")


def test_a_table_can_be_written_read_and_found(shop):
    shop.sink(ORDERS, Target(table="orders"))
    assert shop.scan(Target(table="orders")).filter(pl.col("id") > 1).collect().height == 2
    assert shop.scan(Target(query="SELECT SUM(amount) AS total FROM orders")).collect().item() == 4.0
    assert [entry.name for entry in shop.browse()] == ["orders"]
    assert shop.browse("other") == []


def test_append_adds_rows_and_replace_does_not(shop):
    for mode, rows in (("replace", 3), ("append", 6), ("replace", 3)):
        shop.sink(ORDERS, Target(table="orders", mode=mode))
        assert shop.scan(Target(table="orders")).collect().height == rows


def test_what_a_database_cannot_do_is_refused(shop):
    with pytest.raises(DefinitionError, match="not merged"):
        shop.sink(ORDERS, Target(table="orders", mode="merge"))
    with pytest.raises(DefinitionError, match="not a table name"):
        shop.scan(Target(table="orders; DROP TABLE orders"))


def test_the_password_is_part_of_the_address_only():
    lake = Database(url="postgresql://etl@db:5432/shop", password="p@ss/word")
    assert lake.address() == "postgresql://etl:p%40ss%2Fword@db:5432/shop"
    assert "p@ss" not in lake.identity()
