"""Files over SSH, against a small server inside the test."""

import os
from collections.abc import Generator
from io import StringIO
from pathlib import Path
from typing import Any

import paramiko
import polars as pl
import pytest

from datenstrecke.connections.tests.types.sftp_server import Server, serving
from datenstrecke.connections.types import Place
from datenstrecke.connections.types.sftp import Sftp
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.projects.tests.folders import Folder

ORDERS = pl.LazyFrame({"id": [1, 2, 3], "amount": [1.5, 2.5, None]})


@pytest.fixture
def server(tmp_path: Path) -> Generator[Server]:
    (tmp_path / "remote/exports/old").mkdir(parents=True)
    for day in (1, 2, 3):
        ORDERS.with_columns(day=pl.lit(day)).sink_csv(tmp_path / f"remote/exports/{day}.csv")
    with serving(tmp_path / "remote") as found:
        yield found


def connection(server: Server, **given: Any) -> Sftp:
    values = {"host": "127.0.0.1", "port": server.port, "user": "etl", "password": "hush"}
    return Sftp(**{**values, "host_key": server.key.fingerprint, **given})


@pytest.mark.parametrize("root", ["", "/exports", "exports/"])
def test_files_are_found_and_read(server, root):
    files, inside = connection(server, root=root), "" if root else "exports/"
    found = files.scan(Place(path=f"{inside}*.csv", file_column="file")).collect()
    assert found["file"].unique(maintain_order=True).to_list() == [f"{inside}{day}.csv" for day in (1, 2, 3)]
    assert found["day"].sum() == 18
    assert files.scan(Place(path=f"{inside}2.csv")).filter(pl.col("id") > 1).collect().height == 2
    entries = [(entry.path, entry.kind) for entry in files.browse(inside)]
    assert entries == [(f"{inside}old", "directory"), *((f"{inside}{day}.csv", "file") for day in (1, 2, 3))]
    assert files.browse(f"{inside}nowhere") == []
    with pytest.raises(DefinitionError, match=r"No file at x\.csv") as missing:
        files.scan(Place(path="x.csv"))
    assert missing.value.code == "missing_source"


def test_everything_happens_in_one_session(server):
    files = connection(server)
    files.browse()
    files.state(Place(path="exports/*.csv"))
    files.scan(Place(path="exports/*.csv"))
    assert server.sessions == 1


def test_a_few_rows_need_only_the_first_files(server, monkeypatch):
    files, asked = connection(server), []
    system = files.filesystem()[0]
    fetch = system.get_file
    monkeypatch.setattr(system, "get_file", lambda name, target: (asked.append(name), fetch(name, target)))
    assert files.head(Place(path="exports/*.csv"), 4).collect()["day"].to_list() == [1, 1, 1, 2]
    assert [name.rsplit("/", 1)[1] for name in asked] == ["1.csv", "2.csv"]


@pytest.mark.parametrize("replaces", [True, False])
@pytest.mark.parametrize("suffix", ["parquet", "csv", "xlsx", "json"])
def test_a_file_is_replaced_in_one_go(server, replaces, suffix):
    """A server that cannot put a file in the place of another one gets it in two steps."""
    server.replaces = replaces
    files, place = connection(server), Place(path=f"out/day/orders.{suffix}")
    for frame in (ORDERS, ORDERS.head(2)):
        files.sink(frame, place)
        assert files.scan(place).collect().to_dicts() == frame.collect().to_dicts()
    assert os.listdir(server.root / "out/day") == [f"orders.{suffix}"]


def test_a_change_of_a_file_is_noticed(server):
    files, place = connection(server), Place(path="exports/*.csv")
    before = files.state(place)
    assert files.state(place) == before
    ORDERS.head(1).sink_csv(server.root / "exports/2.csv")
    assert files.state(place) != before


def test_an_unknown_server_is_refused_and_says_how_to_state_its_key(server):
    with pytest.raises(DefinitionError, match="enter it as the host key") as failed:
        connection(server, host_key="").browse()
    assert server.key.fingerprint in failed.value.message
    with pytest.raises(DefinitionError, match="not the one in the connection"):
        connection(server, host_key=paramiko.ECDSAKey.generate().fingerprint).browse()
    line = f"sftp.example.com {server.key.get_name()} {server.key.get_base64()}"
    for stated in (line, server.key.get_base64(), f"# ssh-keyscan\n{line}\n"):
        assert connection(server, host_key=stated).browse()


def test_a_key_signs_in(server):
    text, secret = StringIO(), StringIO()
    server.client_key = paramiko.ECDSAKey.generate()
    server.client_key.write_private_key(text)
    server.client_key.write_private_key(secret, password="pass")
    own = {"password": "", "private_key": text.getvalue()}
    assert connection(server, **own).browse()
    assert connection(server, **{**own, "private_key": secret.getvalue()}, private_key_passphrase="pass").browse()
    for key, message in ((secret.getvalue(), "needs its passphrase"), ("nonsense", "is wrong")):
        with pytest.raises(DefinitionError, match=message):
            connection(server, **{**own, "private_key": key}).browse()


def test_a_wrong_password_is_no_secret(server):
    files = connection(server, password="hushhush")
    with pytest.raises(DefinitionError, match="refuses the sign-in") as failed:
        files.browse()
    assert "hushhush" not in f"{failed.value} {files.identity()}"


def test_what_is_a_folder_of_files_is_refused(server):
    files, table = connection(server), Place(path="exports", format="delta")
    for action in (lambda: files.scan(table), lambda: files.sink(ORDERS, table)):
        with pytest.raises(DefinitionError, match="takes single files"):
            action()
    with pytest.raises(DefinitionError, match="append needs a delta table"):
        files.sink(ORDERS, Place(path="x.csv", mode="append"))


def test_a_missing_library_is_named(server, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "fsspec.implementations.sftp", None)
    with pytest.raises(DefinitionError, match=r"needs paramiko\. Add it"):
        connection(server).browse()


def test_a_flow_reads_and_writes_there(server, folder: Folder):
    folder.write(
        "connections.yaml",
        f"partner: {{type: sftp, host: 127.0.0.1, port: {server.port}, user: etl, password: hush, "
        f"host_key: '{server.key.fingerprint}'}}\n",
    )
    folder.write(
        "flows/main.yaml",
        "datasets:\n  days: {connection: partner, path: exports/*.csv}\n"
        "  best: {connection: partner, path: 'out/${run.date}.csv'}\n"
        "transforms:\n  pick:\n    type: query\n    inputs: {data: days}\n    outputs: {data: best}\n"
        "    ops:\n      - limit: 2\n",
    )
    assert folder.check().diagnostics == []
    assert folder.build() == {"days": "inlined", "pick": "built"}
    assert pl.read_csv(server.root / "out/2026-12-26.csv").height == 2
    assert not folder.plan().work
