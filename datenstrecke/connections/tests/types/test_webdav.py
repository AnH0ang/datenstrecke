"""Files over WebDAV, against a small server inside the test."""

import logging
from collections.abc import Generator
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.connections.tests.types.dav_server import PREFIX, Cloud, serving
from datenstrecke.connections.types import Place
from datenstrecke.connections.types.webdav import WebDav, connected
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.projects.tests.folders import Folder

ORDERS = pl.LazyFrame({"id": [1, 2, 3], "amount": [1.5, 2.5, None]})


@pytest.fixture
def cloud(tmp_path: Path) -> Generator[Cloud]:
    (tmp_path / "cloud/exports/old").mkdir(parents=True)
    for day in (1, 2, 3):
        ORDERS.with_columns(day=pl.lit(day)).sink_csv(tmp_path / f"cloud/exports/{day}.csv")
    with serving(tmp_path / "cloud") as found:
        yield found


def connection(cloud: Cloud, **given: Any) -> WebDav:
    return WebDav(**{"url": cloud.url, "user": "etl", "password": "hush", **given})


@pytest.mark.parametrize("root", ["", "/exports", "exports/"])
def test_files_are_found_and_read(cloud, root):
    files, inside = connection(cloud, root=root), "" if root else "exports/"
    found = files.scan(Place(path=f"{inside}*.csv", file_column="file")).collect()
    assert found["file"].unique(maintain_order=True).to_list() == [f"{inside}{day}.csv" for day in (1, 2, 3)]
    assert found["day"].sum() == 18
    assert files.scan(Place(path=f"{inside}2.csv")).filter(pl.col("id") > 1).collect().height == 2
    entries = [(entry.path, entry.kind, bool(entry.size)) for entry in files.browse(inside)]
    listed = [(f"{inside}{day}.csv", "file", True) for day in (1, 2, 3)]
    assert entries == [(f"{inside}old", "directory", False), *listed]
    assert files.browse("nowhere") == []
    with pytest.raises(DefinitionError, match=r"No file at x\.csv") as missing:
        files.scan(Place(path="x.csv"))
    assert missing.value.code == "missing_source"


def test_only_the_files_that_are_named_are_copied(cloud, monkeypatch):
    files, place = connection(cloud, root="exports"), Place(path="*.csv", file_column="file")
    assert [*files.versions(place)] == ["1.csv", "2.csv", "3.csv"]
    copied, fetch = [], type(files.filesystem()[0]).get_file
    monkeypatch.setattr(
        type(files.filesystem()[0]), "get_file", lambda *given, **more: copied.append(given[1]) or fetch(*given, **more)
    )
    found = files.scan_each(place, ["1.csv", "3.csv"], {}).collect()
    assert found["file"].to_list() == ["1.csv"] * 3 + ["3.csv"] * 3
    assert [name.rsplit("/", 1)[1] for name in copied] == ["1.csv", "3.csv"]


def test_a_folder_is_read_with_what_is_deeper_in_it(cloud):
    ORDERS.with_columns(day=pl.lit(4)).sink_csv(cloud.root / "exports/old/4.csv")
    for path in ("exports", "exports/**/*.csv"):
        found = connection(cloud).scan(Place(path=path, format="csv")).select(pl.col("day").unique()).collect()
        assert sorted(found["day"]) == [1, 2, 3, 4]


@pytest.mark.parametrize("name", ["Größe & Co #1.csv", "50% ?.csv", "a+b;c.csv"])
def test_a_name_can_hold_any_character(cloud, name):
    files, place = connection(cloud), Place(path=f"Ablage 2026/{name}")
    files.sink(ORDERS, place)
    assert (cloud.root / "Ablage 2026" / name).exists()
    assert [entry.name for entry in files.browse("Ablage 2026")] == [name]
    if "?" not in name:
        assert files.scan(place).collect().height == 3


@pytest.mark.parametrize("suffix", ["parquet", "csv", "xlsx", "json"])
def test_a_file_is_replaced_under_its_own_name(cloud, suffix):
    """So the links that somebody has shared go on working, and Nextcloud takes no file that ends in .part."""
    files, place = connection(cloud), Place(path=f"out/day/orders.{suffix}")
    for frame in (ORDERS, ORDERS.head(2)):
        files.sink(frame, place)
        assert files.scan(place).collect().to_dicts() == frame.collect().to_dicts()
    assert [path for method, path, _ in cloud.asked if method == "PUT"] == [f"{PREFIX}/out/day/orders.{suffix}"] * 2
    assert [path for method, path, _ in cloud.asked if method == "MKCOL"] == [f"{PREFIX}/out", f"{PREFIX}/out/day"]


def test_a_change_of_a_file_is_noticed(cloud):
    files, place = connection(cloud), Place(path="exports/*.csv")
    before = files.state(place)
    assert files.state(place) == before
    text = (cloud.root / "exports/2.csv").read_text()
    # As long as before, so only the ETag tells.
    (cloud.root / "exports/2.csv").write_text(text.replace("2.5", "9.5"))
    assert files.state(place) != before
    assert files.exists(place)
    assert not files.exists(Place(path="nothing/*.csv"))


def test_a_few_rows_need_only_the_first_files(cloud):
    assert connection(cloud).head(Place(path="exports/*.csv"), 4).collect()["day"].to_list() == [1, 1, 1, 2]
    assert cloud.methods().count("GET") == 2


def test_the_sign_in_is_in_no_error_and_no_log(cloud, caplog):
    caplog.set_level(logging.DEBUG)
    files = connection(cloud, password="hushhush")
    with pytest.raises(DefinitionError, match="Nextcloud with a second factor needs an app password") as failed:
        files.browse()
    assert failed.value.field == "connection"
    shown = f"{failed.value} {caplog.text} {files.identity()} {connected(files)}"
    assert "hush" not in shown
    assert "Basic " not in shown


@pytest.mark.parametrize(
    ("refusal", "error", "message"),
    [
        (
            (301, {"Location": "https://cloud.test/dav/?token=hush"}),
            DefinitionError,
            "leads to https://cloud.test/dav/. Ent",
        ),
        ((405, {}), DefinitionError, "not the address of WebDAV"),
        ((200, {}), DefinitionError, "does not speak WebDAV"),
        ((403, {}), StepError, "does not allow it"),
        ((507, {}), StepError, "no space left"),
        ((503, {}), ConnectionError, "answered 503"),
        ((423, {}), ConnectionError, "answered 423"),
    ],
)
def test_a_refusal_says_what_to_do(cloud, refusal, error, message):
    cloud.refusal = refusal
    with pytest.raises(error, match=message) as failed:
        connection(cloud).browse()
    assert "hush" not in str(failed.value)
    # Nobody else gets the password: a redirect is not followed.
    assert len(cloud.asked) == 1


def test_a_wrong_address_does_not_pass_the_test(cloud):
    with pytest.raises(DefinitionError, match=r"There is no folder at .*/nowhere"):
        connection(cloud, root="nowhere").browse()
    with pytest.raises(ConnectionError, match="refused"):
        connection(cloud, url="http://127.0.0.1:9").browse()


def test_a_server_cannot_put_files_anywhere_on_this_machine(cloud):
    """It says what is in a folder, and the names end up in one here."""
    ok = "<d:propstat><d:prop><d:resourcetype/></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>"
    for name in ("exports/../../../evil.csv", "exports/..", "other/evil.csv", "../evil.csv"):
        cloud.more += f"<d:response><d:href>{PREFIX}/{name}</d:href>{ok}</d:response>"
    names = [name for name, _ in connection(cloud).listing("exports/*")]
    assert names == ["/exports/1.csv", "/exports/2.csv", "/exports/3.csv"]


@pytest.mark.parametrize("url", ["ftp://x.test", "https://etl:hush@x.test", "https://x.test/?a=b"])
def test_an_address_holds_no_secret(url):
    with pytest.raises(ValidationError):
        WebDav(url=url)


def test_what_is_a_folder_of_files_is_refused(cloud):
    files, table = connection(cloud), Place(path="exports", format="delta")
    for action in (lambda: files.scan(table), lambda: files.sink(ORDERS, table)):
        with pytest.raises(DefinitionError, match="takes single files"):
            action()


def test_a_flow_reads_and_writes_there(cloud, folder: Folder):
    folder.write("connections.yaml", f"cloud: {{type: webdav, url: '{cloud.url}', user: etl, password: hush}}\n")
    folder.write(
        "flows/main.yaml",
        "datasets:\n  days: {connection: cloud, path: exports/*.csv}\n"
        "  best: {connection: cloud, path: 'out/${run.date}.csv'}\n"
        "transforms:\n  pick:\n    type: query\n    inputs: {data: days}\n    outputs: {data: best}\n"
        "    ops:\n      - limit: 2\n",
    )
    assert folder.check().diagnostics == []
    assert folder.build() == {"days": "inlined", "pick": "built"}
    assert pl.read_csv(cloud.root / "out/2026-12-26.csv").height == 2
    assert not folder.plan().work
