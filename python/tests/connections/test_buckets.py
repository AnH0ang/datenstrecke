"""A store that speaks S3, and an Iceberg catalog that keeps its tables there. Both run in Docker, and only when they
are asked for: `just test-python -m servers`."""

import json
from collections.abc import Generator
from typing import Any, NamedTuple

import polars as pl
import pytest

from datenstrecke.connections import BaseConnection, Place
from tests.conftest import Folder
from tests.connections.servers import FRAME, PASSWORD, values, wait

pytestmark = [pytest.mark.servers, pytest.mark.xdist_group("server-buckets")]

KEY = {"AWS_ACCESS_KEY_ID": "lake", "AWS_SECRET_ACCESS_KEY": PASSWORD, "AWS_REGION": "us-east-1"}


class Lake(NamedTuple):
    endpoint: str
    catalog: str

    @property
    def credentials(self) -> dict[str, Any]:
        return {
            "endpoint_url": self.endpoint,
            "region": "us-east-1",
            "access_key_id": "lake",
            "secret_access_key": PASSWORD,
        }


@pytest.fixture(scope="module")
def lake() -> Generator[Lake]:
    import pyarrow.fs
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.network import Network

    with Network() as network:
        store = DockerContainer("chrislusf/seaweedfs:latest").with_command("server -s3 -dir=/tmp")
        catalog = DockerContainer("apache/iceberg-rest-fixture:latest")
        settings = {
            "CATALOG_WAREHOUSE": "s3://warehouse/",
            "CATALOG_IO__IMPL": "org.apache.iceberg.aws.s3.S3FileIO",
            "CATALOG_S3_ENDPOINT": "http://store:8333",
            "CATALOG_S3_PATH__STYLE__ACCESS": "true",
        }
        for name, value in KEY.items():
            store, catalog = store.with_env(name, value), catalog.with_env(name, value)
        for name, value in settings.items():
            catalog = catalog.with_env(name, value)
        store = store.with_network(network).with_network_aliases("store").with_exposed_ports(8333)
        with store, catalog.with_network(network).with_exposed_ports(8181):
            endpoint = f"http://{store.get_container_host_ip()}:{store.get_exposed_port(8333)}"
            files = pyarrow.fs.S3FileSystem(
                access_key="lake",
                secret_key=PASSWORD,
                endpoint_override=endpoint,
                region="us-east-1",
                allow_bucket_creation=True,
            )
            wait(lambda: files.create_dir("warehouse"))
            yield Lake(endpoint, f"http://{catalog.get_container_host_ip()}:{catalog.get_exposed_port(8181)}")


@pytest.fixture
def folder(lake: Lake, shop: Folder) -> Folder:
    bucket = {"type": "s3", "bucket": "warehouse/raw", **lake.credentials}
    shop.write("connections.yaml", json.dumps({"files": {"type": "local", "root": "data"}, "lake": bucket}))
    FRAME.write_parquet(shop.root / "data/given.parquet")
    return shop


def flow(folder: Folder, datasets: dict[str, Any], transforms: dict[str, Any]) -> dict[str, dict[str, Any]]:
    folder.write("flows/main.yaml", json.dumps({"datasets": datasets, "transforms": transforms}))
    results = folder.build()
    assert {result["status"] for result in results.values()} <= {"built", "inlined", "reused"}, results
    return results


@pytest.mark.parametrize("name", ["orders.parquet", "deep/er/orders.csv", "orders.xlsx", "orders.ndjson"])
def test_files_go_into_a_bucket_and_come_back(folder: Folder, name: str) -> None:
    given = {"given": {"connection": "files", "path": "given.parquet"}}
    there = {"there": {"connection": "lake", "path": name}}
    few = {"type": "query", "inputs": {"data": "given"}, "outputs": {"data": "there"}}
    few["ops"] = [{"select": ["id", "kind", "ratio"]}]
    flow(folder, given | there, {"publish": few})
    copy = {"type": "limit", "inputs": {"data": "there"}, "outputs": {"data": "copy"}, "rows": 9}
    flow(folder, there, {"fetch": copy})
    expected = FRAME.select("id", "kind", pl.col("ratio").fill_nan(None))
    found = folder.frame("copy").with_columns(pl.col("ratio").cast(pl.Float64).fill_nan(None))
    assert values(found) == values(expected)
    # What did not change is not read again.
    assert folder.statuses()["fetch"] == "reused"


def test_a_delta_table_in_a_bucket_grows(folder: Folder) -> None:
    given = {"given": {"connection": "files", "path": "given.parquet"}}
    there = {"there": {"connection": "lake", "path": "grown", "format": "delta", "mode": "append"}}
    few = {"type": "query", "inputs": {"data": "given"}, "outputs": {"data": "there"}, "ops": [{"select": ["id"]}]}
    flow(folder, given | there, {"publish": few})
    folder.build(force=True)
    copy = {"type": "limit", "inputs": {"data": "there"}, "outputs": {"data": "copy"}, "rows": 9}
    flow(folder, {"there": {"connection": "lake", "path": "grown", "format": "delta"}}, {"fetch": copy})
    assert folder.frame("copy").height == 2 * FRAME.height


def test_a_rest_catalog_takes_other_columns_again_and_again(lake: Lake) -> None:
    iceberg = BaseConnection.parse({"type": "iceberg", "uri": lake.catalog, **lake.credentials})
    wait(iceberg.browse)
    one, two = pl.LazyFrame({"id": [1], "kind": ["a"]}), pl.LazyFrame({"id": ["x"], "amount": [1.5]})
    for frame in (one, one, two, one, two):
        iceberg.sink(frame, Place(table="shop.orders"))
        assert iceberg.scan(Place(table="shop.orders")).collect().to_dicts() == frame.collect().to_dicts()
    merge = Place(table="shop.merged", mode="merge", keys=["id"])
    for ids in ([1, 2], [2, 3]):
        iceberg.sink(pl.LazyFrame({"id": ids, "last": [ids[0]] * 2}), merge)
    assert iceberg.scan(merge).collect().sort("id").rows() == [(1, 1), (2, 2), (3, 2)]
    assert [entry.name for entry in iceberg.browse()] == ["shop.merged", "shop.orders"]
