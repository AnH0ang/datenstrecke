"""Real servers in Docker. They are left out unless they are asked for: `just test-backend -m servers`."""

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import polars as pl
import pytest

from datenstrecke.connections.tests.types.sftp_server import serving
from datenstrecke.connections.types import BaseConnection, Place
from datenstrecke.core.exceptions import DefinitionError

pytestmark = pytest.mark.servers

PASSWORD = "P@ss/word1"
IMAGES: dict[str, tuple[str, int, dict[str, str], dict[str, Any]]] = {
    "mysql": (
        "mysql:9",
        3306,
        {"MYSQL_ROOT_PASSWORD": PASSWORD, "MYSQL_DATABASE": "shop"},
        {"user": "root", "database": "shop", "encryption": "required"},
    ),
    "sqlserver": (
        "mcr.microsoft.com/mssql/server:2022-latest",
        1433,
        {"ACCEPT_EULA": "Y", "MSSQL_SA_PASSWORD": PASSWORD, "MSSQL_MEMORY_LIMIT_MB": "1500"},
        {"user": "sa", "database": "master", "encryption": "required"},
    ),
    "oracle": (
        "gvenzl/oracle-free:23-slim-faststart",
        1521,
        {"ORACLE_PASSWORD": "Secret_1", "APP_USER": "shop", "APP_USER_PASSWORD": PASSWORD},
        {"user": "shop", "service_name": "FREEPDB1"},
    ),
}
FRAME = pl.DataFrame(
    {
        "id": [1, 2, 3],
        "huge": [2**64 - 1, None, 0],
        "price": [Decimal("22222.25"), None, Decimal("0.10")],
        "ratio": [1 / 3, float("nan"), None],
        "name": ["Zoë 🚲", None, "x" * 5000],
        "kind": ["a", "b", None],
        "day": [date(2026, 1, 2), None, date(1999, 12, 31)],
        "at": [datetime(2026, 1, 2, 3, 4, 5, 678901), None, datetime(1999, 12, 31, 23, 59, 59)],
        "zoned": [datetime(2026, 1, 2, 3, 4, 5, 678901, tzinfo=UTC)] * 3,
        "raw": [b"\x00\xff", None, b"x"],
        "Mixed Case %": [1, 2, 3],
    },
    schema_overrides={"huge": pl.UInt64, "price": pl.Decimal(12, 2), "kind": pl.Categorical},
)


def wait(ready: Callable[[], Any], seconds: int = 100) -> None:
    end = time.monotonic() + seconds
    while True:
        try:
            ready()
            return
        except Exception:
            if time.monotonic() > end:
                raise
            time.sleep(1)


@contextmanager
def started(name: str) -> Generator[BaseConnection]:
    from testcontainers.core.container import DockerContainer

    image, port, environment, given = IMAGES[name]
    container = DockerContainer(image).with_exposed_ports(port)
    if name == "sqlserver":
        container = container.with_kwargs(platform="linux/amd64")
    for key, value in environment.items():
        container = container.with_env(key, value)
    with container:
        address = {"host": container.get_container_host_ip(), "port": container.get_exposed_port(port)}
        connection = BaseConnection.parse({"type": name, "password": PASSWORD, **address, **given})
        wait(connection.browse)
        yield connection


@pytest.fixture(
    scope="module",
    params=[pytest.param(name, marks=pytest.mark.xdist_group(f"server-{name}")) for name in IMAGES],
)
def server(request):
    with started(request.param) as connection:
        yield connection


def values(frame: pl.DataFrame) -> dict[str, list[Any]]:
    """Without what the databases do not tell apart: a day from its midnight, 1 from 1.0, and a zone from UTC."""
    found = {}
    for column in frame.iter_columns():
        items = column.to_list()
        if isinstance(column.dtype, pl.Datetime | pl.Date):
            texts = [None if item is None else item.isoformat().removesuffix("+00:00") for item in items]
            items = [text and text.removesuffix("T00:00:00") for text in texts]
        found[column.name.lower()] = items
    return found


def test_every_type_survives_each_mode(server):
    for mode, times in (("replace", 1), ("append", 2), ("replace", 1)):
        server.sink(FRAME.lazy(), Place(table="round_trip", mode=mode))
        found = server.scan(Place(table="round_trip")).collect()
        assert found.height == times * 3
    expected = FRAME.with_columns(pl.col("ratio").fill_nan(None))
    assert values(found.sort(found.columns[0])) == values(expected)
    assert any(entry.name.lower().endswith("round_trip") for entry in server.browse())


def test_columns_are_matched_by_name_and_filters_run_there(server):
    server.sink(pl.LazyFrame({"a": [1], "b": ["x"], "c": [1.5]}), Place(table="ordered"))
    server.sink(pl.LazyFrame({"c": [2.5], "a": [2]}), Place(table="ordered", mode="append"))
    rows = server.scan(Place(table="ordered")).collect()
    assert sorted((int(row[0]), *row[1:]) for row in rows.rows()) == [(1, "x", 1.5), (2, None, 2.5)]
    assert server.scan(Place(query="SELECT a FROM ordered WHERE c > 2")).collect().height == 1
    with pytest.raises(Exception, match=r"(?i)missing") as failed:
        server.sink(pl.LazyFrame({"missing": ["a value of a row"]}), Place(table="ordered", mode="append"))
    assert "a value of a row" not in str(failed.value)


def test_a_merge_updates_and_adds(server):
    """With every type, a key of two parts and a text longer than most columns take."""
    place = Place(table="merged", mode="merge", keys=["id", "Mixed Case %"])
    rows = FRAME.with_columns(pl.col("ratio").fill_nan(None))
    server.sink(rows[[0, 2]].lazy(), place)
    changed = rows.with_columns(pl.lit(Decimal("1.50")).cast(pl.Decimal(12, 2)).alias("price"))
    for _ in range(2):
        server.sink(changed.tail(2).lazy(), place)
        found = server.scan(place).collect()
        assert values(found.sort(found.columns[0])) == values(pl.concat([rows.head(1), changed.tail(2)]))
    server.sink(rows.select(place.keys).lazy(), place)
    assert server.scan(place).collect().height == 3
    assert not [entry.name for entry in server.browse() if "datenstrecke_rows" in entry.name.lower()]


def test_a_merge_that_fails_changes_nothing(server):
    """The update works, and then a row does not fit into the table."""
    place = Place(table="ruled", mode="merge", keys=["id"])
    with server.engine().begin() as connection:
        connection.exec_driver_sql("CREATE TABLE ruled (id INT, amount INT NOT NULL)")
    server.sink(pl.LazyFrame({"id": [1], "amount": [1]}), place)
    with pytest.raises(Exception, match=r"(?i)null"):
        server.sink(pl.LazyFrame({"id": [2, 1], "amount": [None, 5]}), place)
    assert [int(value) for value in server.scan(place).collect().row(0)] == [1, 1]


def test_a_wrong_password_is_reported_soon(server):
    start = time.monotonic()
    with pytest.raises(pl.exceptions.ComputeError, match=r"(?i)denied|failed|invalid") as failed:
        server.model_copy(update={"password": "wrong-secret"}).scan(Place(table="ordered")).collect()
    assert time.monotonic() - start < 15
    assert "wrong-secret" not in str(failed.value)


@pytest.fixture(scope="module")
def lake() -> Generator[BaseConnection]:
    """A REST catalog, with its files in a store that speaks S3."""
    import pyarrow.fs
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.network import Network

    key = {"AWS_ACCESS_KEY_ID": "lake", "AWS_SECRET_ACCESS_KEY": PASSWORD, "AWS_REGION": "us-east-1"}
    with Network() as network:
        store = DockerContainer("chrislusf/seaweedfs:latest").with_command("server -s3 -dir=/tmp")
        catalog = DockerContainer("apache/iceberg-rest-fixture:latest")
        settings = {
            "CATALOG_WAREHOUSE": "s3://warehouse/",
            "CATALOG_IO__IMPL": "org.apache.iceberg.aws.s3.S3FileIO",
            "CATALOG_S3_ENDPOINT": "http://store:8333",
            "CATALOG_S3_PATH__STYLE__ACCESS": "true",
        }
        for name, value in key.items():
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
            connection = BaseConnection.parse(
                {
                    "type": "iceberg",
                    "uri": f"http://{catalog.get_container_host_ip()}:{catalog.get_exposed_port(8181)}",
                    "endpoint_url": endpoint,
                    "region": "us-east-1",
                    "access_key_id": "lake",
                    "secret_access_key": PASSWORD,
                }
            )
            wait(connection.browse)
            yield connection


@pytest.mark.xdist_group("server-iceberg")
def test_a_rest_catalog_takes_other_columns_again_and_again(lake):
    one, two = pl.LazyFrame({"id": [1], "kind": ["a"]}), pl.LazyFrame({"id": ["x"], "amount": [1.5]})
    for frame in (one, one, two, one, two):
        lake.sink(frame, Place(table="shop.orders"))
        assert lake.scan(Place(table="shop.orders")).collect().to_dicts() == frame.collect().to_dicts()
    merge = Place(table="shop.merged", mode="merge", keys=["id"])
    for ids in ([1, 2], [2, 3]):
        lake.sink(pl.LazyFrame({"id": ids, "last": [ids[0]] * 2}), merge)
    assert lake.scan(merge).collect().sort("id").rows() == [(1, 1), (2, 2), (3, 2)]
    assert [entry.name for entry in lake.browse()] == ["shop.merged", "shop.orders"]


def test_it_is_reached_through_an_ssh_server(server, tmp_path):
    with serving(tmp_path) as ssh:
        given = {"ssh_host": "127.0.0.1", "ssh_port": ssh.port, "ssh_user": "etl", "ssh_password": "hush"}
        behind = server.model_copy(update={**given, "ssh_host_key": ssh.key.fingerprint})
        place = Place(table="through_ssh")
        behind.sink(FRAME.lazy(), place)
        assert behind.scan(place).collect().height == 3
        assert ssh.sessions == 1
        behind.close()
    assert server.scan(place).collect().height == 3


@pytest.mark.xdist_group("server-nextcloud")
def test_nextcloud_takes_files_and_says_when_they_change():
    from testcontainers.core.container import DockerContainer

    container = DockerContainer("nextcloud:32-apache").with_exposed_ports(80)
    given = {"SQLITE_DATABASE": "nextcloud", "NEXTCLOUD_ADMIN_USER": "etl", "NEXTCLOUD_ADMIN_PASSWORD": PASSWORD}
    for key, value in given.items():
        container = container.with_env(key, value)
    with container:
        address = f"http://localhost:{container.get_exposed_port(80)}/remote.php/dav/files/etl"
        connection = BaseConnection.parse({"type": "webdav", "url": address, "user": "etl", "password": PASSWORD})
        wait(connection.browse)
        place = Place(path="Exports 2026/Größe #1.parquet")
        frame = FRAME.select("id", "name", "day")
        connection.sink(frame.lazy(), place)
        before = connection.state(place)
        assert connection.scan(place).collect().equals(frame)
        assert connection.state(place) == before
        connection.sink(frame.head(1).lazy(), place)
        assert connection.state(place) != before
        assert connection.scan(Place(path="Exports 2026/*.parquet")).collect().height == 1
        assert [entry.path for entry in connection.browse("Exports 2026")] == [place.path]
        with pytest.raises(DefinitionError, match="needs an app password"):
            BaseConnection.parse({**connection.model_dump(), "password": "wrong"}).browse()
        with pytest.raises(DefinitionError, match="WebDAV"):
            BaseConnection.parse({**connection.model_dump(), "url": address.split("/remote")[0]}).browse()
