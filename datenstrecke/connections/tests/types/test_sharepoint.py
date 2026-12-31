"""Files in a library of SharePoint, against a stand-in for Microsoft Graph inside the test."""

import logging
import time as clock
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.connections.tests.types.library import SITE, Library, opened
from datenstrecke.connections.types import BaseConnection, Place, graph, web
from datenstrecke.connections.types.sharepoint import SharePoint, connected
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.flows.schemas import schema_of
from datenstrecke.projects.tests.folders import Folder

ORDERS = pl.LazyFrame({"id": [1, 2, 3], "amount": [1.5, 2.5, None]})
APP = {"tenant": "contoso.com", "client_id": "etl"}


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Library]:
    (tmp_path / "library/Reports/old").mkdir(parents=True)
    for day in (1, 2, 3):
        ORDERS.with_columns(day=pl.lit(day)).sink_csv(tmp_path / f"library/Reports/{day}.csv")
    with opened(tmp_path / "library", monkeypatch) as found:
        yield found


def connection(**given: Any) -> SharePoint:
    return SharePoint(**{"site": SITE, **APP, "client_secret": "hush-hush", **given})


@pytest.mark.parametrize("root", ["", "/Reports", "Reports/"])
def test_files_are_found_and_read(library, root):
    files, inside = connection(root=root), "" if root else "Reports/"
    found = files.scan(Place(path=f"{inside}*.csv", file_column="file")).collect()
    assert found["file"].unique(maintain_order=True).to_list() == [f"{inside}{day}.csv" for day in (1, 2, 3)]
    assert found["day"].sum() == 18
    entries = [(entry.path, entry.kind, bool(entry.size)) for entry in files.browse(inside)]
    listed = [(f"{inside}{day}.csv", "file", True) for day in (1, 2, 3)]
    assert entries == [(f"{inside}old", "directory", False), *listed]
    assert files.browse("nowhere") == []
    with pytest.raises(DefinitionError, match=r"No file at x\.csv") as missing:
        files.scan(Place(path="x.csv"))
    assert missing.value.code == "missing_source"
    # One token and one look at the site are enough for all of it.
    assert (library.granted, library.asked("GET", "/drive")) == (1, 1)


def test_a_library_is_found_by_its_name_or_its_address(library):
    ORDERS.sink_csv(library.root.parent / "archive/a.csv")
    for name in ("Archive", "archive"):
        assert [entry.path for entry in connection(library=name).browse()] == ["a.csv"]
    for name in ("Documents", "Shared Documents", ""):
        assert [entry.path for entry in connection(library=name).browse()] == ["Reports"]
    with pytest.raises(DefinitionError, match=r"has no library Budget\. It has Documents, Archive") as missing:
        connection(library="Budget").browse()
    assert missing.value.field == "connection"
    assert [entry.path for entry in connection(site="https://contoso.sharepoint.com/").browse()] == ["Reports"]


@pytest.mark.parametrize("name", ["Größe & Co #1.csv", "50% + (2);x=1.csv", "it's [1].csv"])
def test_a_name_can_hold_any_character(library, name):
    files, place = connection(), Place(path=f"Ablage 2026/{name}")
    files.sink(ORDERS, place)
    assert (library.root / "Ablage 2026" / name).exists()
    assert [entry.name for entry in files.browse("Ablage 2026")] == [name]
    assert "[" in name or files.scan(place).collect().height == 3


@pytest.mark.parametrize("suffix", ["parquet", "csv", "xlsx", "json"])
def test_a_file_is_replaced_and_its_folders_are_made(library, suffix):
    files, place = connection(), Place(path=f"out/day/orders.{suffix}")
    for frame in (ORDERS, ORDERS.head(2)):
        files.sink(frame, place)
        assert files.scan(place).collect().to_dicts() == frame.collect().to_dicts()
    assert (library.asked("PUT"), library.asked("POST", "children")) == (2, 2)


def test_a_large_file_goes_there_in_parts(library, monkeypatch):
    monkeypatch.setattr(graph, "PART", 100)
    waits: list[float] = []
    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=waits.append, monotonic=clock.monotonic))
    # The first part arrives, but the answer to it does not.
    library.lost = 1
    many, place = pl.LazyFrame({"id": range(100)}), Place(path="Reports/many.csv")
    connection().sink(many, place)
    assert connection().scan(place).collect().equals(many.collect())
    assert (library.asked("PUT", "many.csv"), waits) == (4, [2])


def test_an_upload_that_is_gone_is_worth_another_try(library, monkeypatch):
    monkeypatch.setattr(graph, "PART", 100)
    monkeypatch.setattr(library, "part", lambda *_: library.error(404, "The upload session was not found"))
    with pytest.raises(ConnectionError, match="was not found") as failed:
        connection().sink(pl.LazyFrame({"id": range(100)}), Place(path="many.csv"))
    assert "hush" not in str(failed.value)


def test_a_change_of_a_file_is_noticed(library):
    files, place = connection(), Place(path="Reports/*.csv")
    before = files.state(place)
    assert files.state(place) == before
    text = (library.root / "Reports/2.csv").read_text()
    # As long as before, so only the tag tells.
    (library.root / "Reports/2.csv").write_text(text.replace("2.5", "9.5"))
    assert files.state(place) != before
    assert files.exists(place)
    assert not files.exists(Place(path="nothing/*.csv"))


def test_a_few_rows_need_only_the_first_files(library):
    assert connection().head(Place(path="Reports/*.csv"), 4).collect()["day"].to_list() == [1, 1, 1, 2]
    assert sum(path.startswith("/v1/hush/") for _, path, _, _ in library.service.asked) == 2


def test_no_secret_is_in_an_error_or_a_log(library, caplog, monkeypatch):
    """Also not the addresses that Graph hands out, which open a file for everybody."""
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(graph, "PART", 10)
    files = connection()
    files.sink(ORDERS, Place(path="Reports/1.csv"))
    files.scan(Place(path="Reports/1.csv"))
    assert "localhost" in caplog.text
    shown = [files.identity(), repr(connected(files))]
    with pytest.raises(DefinitionError, match=r"Invalid client secret provided: •••\. It gave no token") as wrong:
        connection(client_secret="hush/hush").browse()
    library.refusal = library.error(400, "No tok-hush-1 for hush-hush")
    with pytest.raises(DefinitionError, match="No ••• for •••") as refused:
        files.browse()
    library.refusal = None
    monkeypatch.setattr(library, "described", lambda *_: {"@microsoft.graph.downloadUrl": "http://localhost:9/hush"})
    with pytest.raises(ConnectionError, match=r"1\.csv: .*refused") as gone:
        connected(files).get_file("/Reports/1.csv", "nowhere")
    shown += [str(error.value) for error in (wrong, refused, gone)]
    assert "hush" not in "\n".join([*shown, caplog.text])


@pytest.mark.parametrize(
    ("status", "error", "message"),
    [
        (403, DefinitionError, "has to grant the app Sites.Selected, and the role read or write on this site"),
        (401, DefinitionError, "has to grant the app Sites.Selected"),
        (404, DefinitionError, f"There is no site at {SITE}. Enter the address of the site alone"),
        (423, ConnectionError, "Told so"),
        (400, DefinitionError, "answered 400 Bad Request: Told so$"),
    ],
)
def test_a_refusal_says_what_to_do(library, status, error, message):
    if status == 423:
        connection().browse()
    library.refusal = library.error(status, "Told so.")
    with pytest.raises(error, match=message):
        connection().browse()


def test_it_waits_as_long_as_microsoft_says(library, monkeypatch):
    waits: list[float] = []

    def wait(seconds: float) -> None:
        waits.append(seconds)
        library.refusal = None

    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=wait, monotonic=clock.monotonic))
    library.refusal = library.error(429, "Too many requests", **{"Retry-After": "7"})
    assert connection().scan(Place(path="Reports/1.csv")).collect().height == 3
    assert waits == [7]


@pytest.mark.parametrize("path", ["Reports/*.csv", "Reports", "Reports/1.csv"])
def test_a_server_that_does_not_answer_is_no_missing_file(library, monkeypatch, path):
    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=lambda _: None, monotonic=clock.monotonic))
    files, place = connection(), Place(path=path, format="csv")
    assert files.exists(place)
    library.refusal = library.error(503, "Try later")
    for ask in (files.scan, files.state, files.exists):
        with pytest.raises(ConnectionError, match="answered 503"):
            ask(place)


def test_a_folder_that_is_not_there_does_not_pass_the_test(library):
    with pytest.raises(DefinitionError, match="There is no folder Reprots in the library"):
        connection(root="Reprots").browse()


def test_a_file_that_may_not_be_downloaded(library, monkeypatch):
    described = library.described
    kept = "@microsoft.graph.downloadUrl"
    monkeypatch.setattr(library, "described", lambda *given: {**described(*given), kept: None})
    with pytest.raises(StepError, match=r"/Reports/1\.csv: Microsoft does not let the app download it"):
        connection().scan(Place(path="Reports/1.csv"))


def test_a_folder_that_somebody_else_makes_is_as_good(library, monkeypatch):
    files = connected(connection())
    monkeypatch.setattr(files, "exists", lambda path: False)
    files.makedirs("/Reports/old")
    assert library.asked("POST", "children") == 2


def test_a_server_cannot_put_files_anywhere_on_this_machine(library, monkeypatch):
    names = iter(["../evil.csv", "..", "1.csv", "a/b.csv"])
    described = library.described
    monkeypatch.setattr(
        library, "described", lambda place, name: {**described(place, name), "file": {}, "name": next(names)}
    )
    library.page = 10
    assert [item["name"] for item in connected(connection()).ls("/Reports")] == ["/Reports/1.csv"]


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"site": "https://sharepoint.contoso.local/sites/Finance"}, "under sharepoint.com"),
        ({"site": "https://contoso.sharepoint.com.evil.test/sites/Finance"}, "under sharepoint.com"),
        ({"site": f"{SITE}/Shared Documents/Forms/AllItems.aspx?id=1"}, "shown to everybody"),
        ({"root": "a/../.."}, "must stay inside the library"),
        ({"tenant": "contoso.com/x"}, "should match pattern"),
    ],
)
def test_what_leads_nowhere_is_refused(given, message):
    with pytest.raises(ValidationError, match=message):
        connection(**given)


def test_the_secret_of_the_app_is_one_in_the_schema():
    found = BaseConnection.parse({"type": "sharepoint", "site": SITE, **APP})
    assert found.identity() == SITE
    assert schema_of("connection")["$defs"][type(found).__name__]["properties"]["client_secret"]["writeOnly"]


def test_a_flow_reads_and_writes_there(library, folder: Folder):
    given = f"site: '{SITE}', tenant: contoso.com, client_id: etl, client_secret: hush-hush"
    folder.write("connections.yaml", f"finance: {{type: sharepoint, {given}}}\n")
    folder.write(
        "flows/main.yaml",
        "datasets:\n  days: {connection: finance, path: Reports/*.csv}\n"
        "  best: {connection: finance, path: 'out/${run.date}.xlsx'}\n"
        "transforms:\n  pick:\n    type: query\n    inputs: {data: days}\n    outputs: {data: best}\n"
        "    ops:\n      - limit: 2\n",
    )
    assert folder.check().diagnostics == []
    assert folder.build() == {"days": "inlined", "pick": "built"}
    assert pl.read_excel(library.root / "out/2026-12-26.xlsx").height == 2
    assert not folder.plan().work


def test_a_build_fetches_only_what_has_changed(library, folder: Folder):
    """What Microsoft says about the content of a file is enough to leave it alone."""
    given = f"site: '{SITE}', tenant: contoso.com, client_id: etl, client_secret: hush-hush"
    folder.write("connections.yaml", f"team: {{type: sharepoint, {given}}}\n")
    source = "{connection: team, path: Reports/*.csv, file_column: file, incremental: true}"
    folder.write("flows/main.yaml", f"datasets:\n  orders: {source}\n")
    assert folder.build(["orders"]) == {"orders": "built"}
    ORDERS.with_columns(day=pl.lit(20)).sink_csv(library.root / "Reports/2.csv")
    ORDERS.with_columns(day=pl.lit(4)).sink_csv(library.root / "Reports/4.csv")
    assert folder.build(["orders"]) == {"orders": "built"}
    manifest = folder.workspace().snapshot("orders")
    assert manifest
    assert manifest.files
    assert (manifest.files.read, manifest.files.kept, manifest.files.gone) == (2, 2, 0)
    assert folder.local().store().scan(manifest).collect()["day"].unique(maintain_order=True).to_list() == [1, 20, 3, 4]
