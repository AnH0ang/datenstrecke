"""Real servers in Docker, and the rows that they are given."""

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, NamedTuple

import polars as pl

PASSWORD = "P@ss/word1"


class Server(NamedTuple):
    image: str
    port: int
    environment: dict[str, str]
    connection: dict[str, Any]
    platform: str | None = None


SERVERS = {
    "mysql": Server(
        "mysql:8.4",
        3306,
        {"MYSQL_ROOT_PASSWORD": PASSWORD, "MYSQL_DATABASE": "shop"},
        {"type": "mysql", "user": "root", "database": "shop"},
    ),
    # This one has no encryption.
    "mariadb": Server(
        "mariadb:10.11",
        3306,
        {"MARIADB_ROOT_PASSWORD": PASSWORD, "MARIADB_DATABASE": "shop"},
        {"type": "mysql", "user": "root", "database": "shop"},
    ),
    "postgres": Server(
        "postgres:18", 5432, {"POSTGRES_PASSWORD": PASSWORD}, {"type": "database", "url": "postgresql://postgres@"}
    ),
    "sqlserver": Server(
        "mcr.microsoft.com/mssql/server:2022-latest",
        1433,
        {"ACCEPT_EULA": "Y", "MSSQL_SA_PASSWORD": PASSWORD, "MSSQL_MEMORY_LIMIT_MB": "1500"},
        {"type": "sqlserver", "user": "sa", "database": "master", "encryption": "required"},
        "linux/amd64",
    ),
    "oracle": Server(
        "gvenzl/oracle-free:23-slim-faststart",
        1521,
        {"ORACLE_PASSWORD": "Secret_1", "APP_USER": "shop", "APP_USER_PASSWORD": PASSWORD},
        {"type": "oracle", "user": "shop", "service_name": "FREEPDB1"},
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
def started(name: str) -> Generator[dict[str, Any]]:
    """The connection to a server that is about to be ready."""
    from testcontainers.core.container import DockerContainer

    server = SERVERS[name]
    container = DockerContainer(server.image).with_exposed_ports(server.port)
    if server.platform:
        container = container.with_kwargs(platform=server.platform)
    for key, value in server.environment.items():
        container = container.with_env(key, value)
    with container:
        host, port = container.get_container_host_ip(), container.get_exposed_port(server.port)
        if "url" in server.connection:
            address = {"url": f"{server.connection['url']}{host}:{port}/postgres"}
        else:
            address = {"host": host, "port": int(port)}
        yield {**server.connection, "password": PASSWORD, **address}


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
