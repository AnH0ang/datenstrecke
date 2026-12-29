"""Tables of a real Iceberg catalog, in a SQLite file with its data next to it."""

import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest
from pyiceberg import exceptions

from datenstrecke.connections import Place
from datenstrecke.connections.iceberg import Iceberg
from datenstrecke.errors import DefinitionError
from tests.conftest import Folder

ORDERS = pl.LazyFrame({"id": [1, 2], "kind": ["a", "b"]})
PLACE = Place(table="shop.orders")


@pytest.fixture
def lake(tmp_path: Path) -> Iceberg:
    return Iceberg(uri=f"sqlite:///{tmp_path / 'catalog.db'}", warehouse=f"file://{tmp_path / 'lake'}")


def written(lake: Iceberg, frame: pl.LazyFrame, mode: str, **more: object) -> pl.DataFrame:
    place = Place.model_validate({"table": "shop.orders", "mode": mode, **more})
    lake.sink(frame, place)
    return lake.scan(place).collect().sort("id")


def test_a_table_is_created_replaced_and_appended_to(lake: Iceberg) -> None:
    for mode, rows in (("append", 2), ("append", 4), ("replace", 2), ("replace", 2)):
        assert written(lake, ORDERS, mode).height == rows
    assert [entry.name for entry in lake.browse()] == ["shop.orders"]
    assert lake.browse("other") == []


def test_merge_updates_the_rows_with_a_key_and_adds_the_others(lake: Iceberg) -> None:
    written(lake, ORDERS, "merge", keys=["id"])
    news = pl.LazyFrame({"id": [2, 3], "kind": ["B", "c"]})
    assert written(lake, news, "merge", keys=["id"]).rows() == [(1, "a"), (2, "B"), (3, "c")]


def test_replace_takes_other_columns_again_and_again(lake: Iceberg) -> None:
    other = pl.LazyFrame({"id": ["x"], "amount": [1.5]})
    for frame in (ORDERS, other, ORDERS, other):
        assert written(lake, frame, "replace").to_dicts() == frame.collect().to_dicts()


def test_types_that_iceberg_lacks_become_wider_ones(lake: Iceberg) -> None:
    zone = timezone(timedelta(hours=2))
    frame = pl.LazyFrame(
        {"id": [2**32 - 1], "kind": ["a"], "small": [1], "at": [datetime(2026, 1, 1, tzinfo=zone)]},
        schema={"id": pl.UInt32, "kind": pl.Categorical, "small": pl.Int8, "at": pl.Datetime("ms", "Europe/Berlin")},
    )
    for mode in ("append", "replace"):
        found = written(lake, frame, mode)
    assert found.row(0) == (2**32 - 1, "a", 1, datetime(2025, 12, 31, 22, tzinfo=UTC))


def test_what_is_not_there_is_named(lake: Iceberg) -> None:
    with pytest.raises(DefinitionError, match=r"Not in the catalog: .*shop\.orders") as missing:
        lake.scan(PLACE)
    assert missing.value.code == "missing_source"
    for place in (Place(table="orders"), Place(query="SELECT 1")):
        with pytest.raises(DefinitionError, match=r"as namespace\.name"):
            lake.scan(place)


def test_the_catalogs_of_aws_get_signed_requests() -> None:
    glue = Iceberg(uri="https://glue.eu-central-1.amazonaws.com/iceberg", warehouse="123456789012")
    assert glue.signing() == {
        "rest.sigv4-enabled": "true",
        "rest.signing-name": "glue",
        "rest.signing-region": "eu-central-1",
    }
    assert Iceberg(uri="https://catalog.example.com").signing() == {}


def test_a_dataset_is_read_again_only_after_the_table_changed(shop: Folder, lake: Iceberg) -> None:
    lake.sink(ORDERS, PLACE)
    shop.write("connections.yaml", f"lake: {{type: iceberg, uri: '{lake.uri}', warehouse: '{lake.warehouse}'}}\n")
    shop.write("flows/main.yaml", "datasets:\n  orders: {connection: lake, table: shop.orders}\n")
    assert shop.statuses() == {"orders": "built"}
    assert shop.frame("orders").sort("id").to_dicts() == ORDERS.collect().to_dicts()
    assert shop.reasons()["orders"][0] == "reuse"
    lake.sink(ORDERS, Place(table="shop.orders", mode="append"))
    assert shop.statuses() == {"orders": "built"}
    assert shop.frame("orders").height == 4


@pytest.mark.parametrize(
    ("answer", "error", "text"),
    [
        (exceptions.UnauthorizedError("no"), DefinitionError, "refuses this: no"),
        (exceptions.OAuthError("no"), DefinitionError, "refuses this: no"),
        (exceptions.ServerError("busy"), ConnectionError, "failed: busy"),
    ],
)
def test_what_a_catalog_answers_is_shown_or_tried_again(
    lake: Iceberg, monkeypatch: pytest.MonkeyPatch, answer: Exception, error: type[Exception], text: str
) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise answer

    monkeypatch.setattr("pyiceberg.catalog.load_catalog", refuse)
    for ask in (lake.browse, lambda: lake.scan(PLACE), lambda: lake.sink(ORDERS, PLACE)):
        with pytest.raises(error, match=text):
            ask()


def test_a_missing_library_is_named(lake: Iceberg, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pyiceberg", None)
    with pytest.raises(DefinitionError, match=r"needs polars\[iceberg\]"):
        lake.browse()
