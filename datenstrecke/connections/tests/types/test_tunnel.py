"""Databases behind an SSH server. The database is the Postgres of the tests, and the server is inside the test."""

import socket
import subprocess
import sys
import time
from collections.abc import Generator
from pathlib import Path
from threading import Thread
from typing import Any

import paramiko
import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.connections.tests.types.sftp_server import Server, serving
from datenstrecke.connections.types import BaseConnection, Place
from datenstrecke.connections.types.database import Database
from datenstrecke.connections.types.mysql import MySql
from datenstrecke.connections.types.tunneled import OPEN
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.projects.tests.folders import Folder

ORDERS = pl.DataFrame({"id": [1, 2, 3], "amount": [1.5, 2.5, None]})


@pytest.fixture
def server(tmp_path: Path) -> Generator[Server]:
    with serving(tmp_path) as found:
        yield found
    for connection in [*OPEN]:
        connection.close()


@pytest.fixture
def postgres(transactional_db: None) -> dict[str, Any]:
    """The database of the test, as a connection names it."""
    from django.db import connection

    given = connection.settings_dict
    place = f"{given['HOST']}:{given['PORT']}/{given['NAME']}"
    return {"url": f"postgresql://{given['USER']}@{place}", "password": given["PASSWORD"]}


def behind(server: Server, **given: Any) -> dict[str, Any]:
    own = {"ssh_host": "127.0.0.1", "ssh_port": server.port, "ssh_user": "etl", "ssh_password": "hush"}
    return {**own, "ssh_host_key": server.key.fingerprint, **given}


def closed(server: Server) -> bool:
    """Whether everybody has signed out again. The server hears of it a moment later."""
    end = time.monotonic() + 5
    while server.active and time.monotonic() < end:
        time.sleep(0.02)
    return not server.active


@pytest.fixture
def table(postgres) -> Generator[str]:
    Database(**postgres).sink(ORDERS.lazy(), Place(table="public.behind_ssh"))
    yield "public.behind_ssh"
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("DROP TABLE IF EXISTS public.behind_ssh")


def test_a_database_is_read_written_and_listed_through_it(server, postgres, table):
    connection = Database(**postgres, **behind(server))
    assert connection.scan(Place(table=table)).filter(pl.col("id") > 1).collect().height == 2
    connection.sink(ORDERS.head(1).lazy(), Place(table=table, mode="append"))
    changed = ORDERS.head(1).with_columns(amount=pl.lit(9.0)).lazy()
    connection.sink(changed, Place(table=table, mode="merge", keys=["id"]))
    assert connection.scan(Place(query=f"SELECT SUM(amount) AS total FROM {table}")).collect()["total"][0] == 20.5
    assert table in [entry.name for entry in connection.browse()]
    # One sign-in for all of that, and the database is asked for as the SSH server sees it.
    assert server.sessions == 1
    assert {place[1] for place in server.asked} == {int(postgres["url"].rsplit(":", 1)[1].split("/")[0])}
    connection.close()
    assert closed(server)
    assert connection.scan(Place(table=table)).collect().height == 4
    assert server.sessions == 2


FLOW = """
datasets:
  orders: {connection: crm, table: public.behind_ssh, refresh: never}
  best: {connection: crm, table: public.behind_ssh_out}
transforms:
  pick: {type: query, inputs: {data: orders}, outputs: {data: best}, ops: [{limit: 1}]}
  fail: {type: query, inputs: {data: orders}, outputs: {data: bad}, ops: [{filter: "CAST(id AS DATE) > 1"}]}
"""


def flow_write(folder: Folder, given: dict[str, Any]) -> None:
    lines = "".join(f"  {name}: {value!r}\n" for name, value in given.items())
    folder.write("connections.yaml", f"crm:\n  type: database\n{lines}")
    folder.write("flows/main.yaml", FLOW)


def test_it_lasts_as_long_as_a_step(server, postgres, table, folder: Folder):
    flow_write(folder, {**postgres, **behind(server)})
    plan = folder.plan(["best"])
    workspace = folder.workspace().under(plan.fingerprints())
    before = server.sessions
    from datenstrecke.runs.executor import step_run

    for step in plan.steps:
        assert step_run(workspace, step).status == "built"
        assert not OPEN
        assert closed(server)
    # One for the read, and one for the write.
    assert server.sessions == before + 2


def test_it_is_closed_after_an_error_too(server, postgres, table, folder: Folder):
    flow_write(folder, {**postgres, **behind(server)})
    folder.replace("flows/main.yaml", "table: public.behind_ssh,", "query: 'SELECT 1 / (id - id) FROM behind_ssh',")
    plan = folder.plan(["orders"])
    from datenstrecke.runs.executor import step_run

    result = step_run(folder.workspace().under(plan.fingerprints()), plan.step("orders"))
    assert (result.status, "division by zero" in result.error) == ("failed", True)
    assert not OPEN
    assert closed(server)
    with pytest.raises(OSError, match="refused"):
        socket.create_connection(("127.0.0.1", port_of(server, postgres)))


def test_it_ends_with_the_process_of_a_step_that_is_cancelled(server, postgres):
    """The server kills the process, so nothing gets a chance to tidy up."""
    given = {**postgres, **behind(server)}
    code = f"""
import time
from datenstrecke.connections.types.database import Database
Database(**{given!r}).browse()
print("open", flush=True)
time.sleep(60)
"""
    with subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) as process:
        assert process.stdout
        assert process.stdout.readline() == "open\n"
        assert server.active == 1
        process.kill()
    assert closed(server)


def port_of(server: Server, postgres: dict[str, Any]) -> int:
    """The port at this end of a tunnel that is closed again."""
    connection = Database(**postgres, **behind(server))
    _, port = connection.way("127.0.0.1", int(postgres["url"].rsplit(":", 1)[1].split("/")[0]))
    connection.close()
    return port


def test_a_server_that_nobody_knows_gets_no_password(server, postgres):
    for key, message in (("", "enter it as the host key"), ("SHA256:other", "not the one in the connection")):
        with pytest.raises(DefinitionError, match=message) as failed:
            Database(**postgres, **behind(server, ssh_host_key=key)).browse()
        assert server.key.fingerprint in failed.value.message
    assert not OPEN


def test_a_key_signs_in_and_a_wrong_password_is_not_shown(server, postgres, tmp_path):
    server.client_key = paramiko.ECDSAKey.generate()
    server.client_key.write_private_key_file(str(tmp_path / "key"), password="pass")
    own = {"ssh_password": "", "ssh_private_key": (tmp_path / "key").read_text(), "ssh_private_key_passphrase": "pass"}
    assert Database(**postgres, **behind(server, **own)).browse() is not None
    with pytest.raises(DefinitionError, match=r"The SSH server 127\.0\.0\.1 refuses the sign-in") as failed:
        Database(**postgres, **behind(server, ssh_password="hushhush")).browse()
    connection = Database(**postgres, **behind(server))
    assert "hush" not in f"{failed.value} {connection.identity()}"


def test_a_database_that_the_server_does_not_reach_is_named(server, postgres):
    server.leads = False
    with pytest.raises(ConnectionError, match=r"127\.0\.0\.1 does not get to .*:\d+: .*prohibited"):
        Database(**postgres, **behind(server)).browse()
    assert not OPEN
    assert closed(server)


def test_a_tunnel_that_broke_is_opened_again(server, postgres, table):
    connection = Database(**postgres, **behind(server))
    assert connection.browse()
    server.transports[0].close()
    while OPEN[connection].alive:
        time.sleep(0.02)
    assert connection.scan(Place(table=table)).collect().height == 3
    assert server.sessions == 2


def test_the_same_address_behind_another_server_is_another_place():
    given = {"type": "mysql", "host": "localhost", "database": "shop", "user": "etl", "ssh_user": "x"}
    plain, one, two = (BaseConnection.parse({**given, "ssh_host": host}) for host in ("", "a.test", "b.test"))
    assert plain.identity() == "mysql://localhost:3306/shop"
    assert len({plain.identity(), one.identity(), two.identity()}) == 3


def test_every_driver_goes_the_same_way(server, monkeypatch):
    """What answers is no database, so each of them says so. It is enough that it was asked."""
    listener = socket.create_server(("127.0.0.1", 0))
    heard: list[Any] = []

    def answer() -> None:
        while True:
            try:
                client, _ = listener.accept()
            except OSError:
                return
            heard.append(client)
            client.settimeout(1)
            try:
                client.sendall(b"nobody\n")
                client.recv(100)
            except OSError:
                pass
            client.close()

    Thread(target=answer, daemon=True).start()
    port = listener.getsockname()[1]
    place = {"host": "127.0.0.1", "port": port, "user": "etl", "password": "hush"}
    for own in (
        {"type": "mysql", "database": "x"},
        {"type": "sqlserver", "database": "x"},
        {"type": "oracle", "service_name": "x"},
        {"type": "database", "url": f"postgresql://etl@127.0.0.1:{port}/x"},
    ):
        values = {**({} if own["type"] == "database" else place), **own}
        connection = BaseConnection.parse({**values, **behind(server)})
        before = len(server.asked)
        with pytest.raises(Exception):  # noqa: B017, PT011
            connection.browse()
        # The first one only looks whether there is a way.
        assert len(server.asked) >= before + 2, own["type"]
        assert set(server.asked) == {("127.0.0.1", port)}
        connection.close()
    listener.close()
    assert closed(server)


def test_a_certificate_has_to_be_the_one_of_the_database(server, monkeypatch):
    """The driver compares it with the name of the host, which must not become the end of the tunnel."""
    names: list[str] = []
    connection = MySql(host="db.internal", database="x", user="etl", encryption="verified", **behind(server))
    import pymysql

    class Fake(pymysql.connections.Connection):
        def connect(self, sock: Any = None) -> None:
            names.append(self.host)
            assert sock is not None

    monkeypatch.setattr(pymysql, "connect", Fake)
    monkeypatch.setattr(MySql, "way", lambda self, host, port: ("127.0.0.1", server.port))
    connection.connect()
    assert names == ["db.internal"]
    address = Database(url="postgresql://etl@db.internal/x?sslmode=verify-full", **behind(server))
    monkeypatch.setattr(Database, "way", lambda self, host, port: ("127.0.0.1", 5999) if port == 5432 else None)
    assert address.address() == "postgresql://etl@db.internal:5999/x?hostaddr=127.0.0.1&sslmode=verify-full"


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"type": "mysql", "host": "db", "database": "x", "user": "etl", "ssh_host": "a"}, "needs ssh_user"),
        (
            {"type": "oracle", "host": "db", "service_name": "x", "user": "etl", "ssh_host": "a", "ssh_user": "b"}
            | {"encryption": "verified"},
            "cannot check a certificate through an SSH server",
        ),
    ],
)
def test_what_does_not_go_together_is_refused(given, message):
    with pytest.raises(ValidationError, match=message):
        BaseConnection.parse(given)


def test_a_file_is_behind_no_server(server, tmp_path):
    with pytest.raises(DefinitionError, match="leads to a host and a port"):
        Database(url=f"sqlite:///{tmp_path}/x.db", **behind(server)).browse()
