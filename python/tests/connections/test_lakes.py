"""Folders and buckets with tables that are made of files."""

from pathlib import Path

import polars as pl
import pytest

from datenstrecke.connections import BaseConnection, Place
from datenstrecke.connections.lakes import S3, Azure, Gcs, Local
from datenstrecke.errors import DefinitionError
from tests.conftest import Folder

ORDERS = pl.LazyFrame({"id": [1, 2], "kind": ["a", "b"]})


def written(lake: Local, frame: pl.LazyFrame, mode: str) -> list[tuple]:
    place = Place(path="orders", format="delta", mode=mode, keys=["id"])  # type: ignore[arg-type]
    lake.sink(frame, place)
    return lake.scan(place).collect().sort("id").rows()


def test_a_delta_table_is_replaced_appended_to_and_merged(tmp_path: Path) -> None:
    lake, news = Local(root=str(tmp_path)), pl.LazyFrame({"id": [2, 3], "kind": ["B", "c"]})
    assert lake.state(Place(path="orders", format="delta")) == "version None"
    # The first merge finds no table, and makes one.
    assert written(lake, ORDERS, "merge") == [(1, "a"), (2, "b")]
    assert written(lake, news, "merge") == [(1, "a"), (2, "B"), (3, "c")]
    assert written(lake, ORDERS.head(1), "append") == [(1, "a"), (1, "a"), (2, "B"), (3, "c")]
    assert written(lake, ORDERS, "replace") == [(1, "a"), (2, "b")]
    assert lake.state(Place(path="orders", format="delta")) == "version 3"


def test_other_files_are_none_of_its_business(tmp_path: Path) -> None:
    with pytest.raises(DefinitionError, match="csv files are read by the engine itself"):
        Local(root=str(tmp_path)).scan(Place(path="orders.csv", format="csv"))
    with pytest.raises(DefinitionError, match="listed by the engine"):
        Local(root=str(tmp_path)).browse()


@pytest.mark.parametrize(
    ("given", "address", "keys"),
    [
        ({"type": "s3", "bucket": "b", "region": "eu"}, "s3://b/x", {"aws_region"}),
        ({"type": "gcs", "bucket": "b", "service_account_key": "k"}, "gs://b/x", {"google_service_account_key"}),
        ({"type": "azure", "container": "c", "account_name": "n"}, "az://c/x", {"account_name"}),
        ({"type": "s3", "bucket": "b"}, "s3://b/x", None),
        ({"type": "gcs", "bucket": "b"}, "gs://b/x", None),
    ],
)  # fmt: skip
def test_the_credentials_have_the_names_of_polars(given: dict, address: str, keys: set[str] | None) -> None:
    lake = BaseConnection.parse(given)
    assert isinstance(lake, S3 | Gcs | Azure)
    assert lake.locate(Place(path="x")) == address
    # Without any, the credentials of the machine are looked for.
    assert (lake.storage() and set(lake.storage() or {})) == keys


def test_a_flow_writes_and_reads_a_delta_table(shop: Folder) -> None:
    shop.write("flows/main.yaml", """\
datasets:
  orders: {connection: files, path: orders.parquet}
  kept: {connection: files, path: kept, format: delta}
transforms:
  keep: {type: filter, inputs: {data: orders}, outputs: {data: kept}, where: amount > 15}
""")  # fmt: skip
    assert shop.statuses()["keep"] == "built", shop.check()
    assert Local(root=str(shop.root / "data")).scan(Place(path="kept", format="delta")).collect().height == 3
    shop.write("flows/main.yaml", "datasets:\n  kept: {connection: files, path: kept, format: delta, stored: true}\n")
    assert shop.statuses() == {"kept": "built"}
    assert shop.frame("kept")["id"].sort().to_list() == [2, 3, 4]
