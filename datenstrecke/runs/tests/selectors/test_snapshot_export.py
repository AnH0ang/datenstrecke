import io
import re
import zipfile
from datetime import date, datetime

import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.runs.selectors import exports
from datenstrecke.runs.selectors.exports import csv_chunks, flat, snapshot_export, xlsx_chunks
from datenstrecke.runs.selectors.snapshots import pointers_get
from datenstrecke.runs.tests.utils import build, edit


def test_nothing_is_exported_before_the_first_build(shop):
    with pytest.raises(ApplicationError, match="totals has no rows in work"):
        snapshot_export(project=shop, environment="work", node="totals", ending="csv")


def test_a_snapshot_is_downloaded_in_each_format(shop, owner, inline, client_of, monkeypatch):
    build(shop, owner, inline)
    client, address = client_of(owner), reverse("api:runs:node-export", args=["shop", "totals"])

    def download(**query):
        response = client.get(address, {"env": "work", **query})
        return response, b"".join(response.streaming_content)

    rows = {("a", 4.0), ("b", 2.0)}
    response, content = download()
    assert set(pl.read_parquet(content).iter_rows()) == rows
    assert response["Content-Disposition"] == 'attachment; filename="totals.parquet"'
    response, content = download(file="csv")
    assert set(pl.read_csv(content).iter_rows()) == rows
    assert response["Content-Disposition"] == 'attachment; filename="totals.csv"'
    response, content = download(file="csv", decimal_comma="true")
    assert content.decode("utf-8-sig").splitlines()[0] == "kind;amount"
    assert b"4,0" in content
    response, content = download(file="xlsx")
    assert "xl/worksheets/sheet1.xml" in zipfile.ZipFile(io.BytesIO(content)).namelist()
    assert client.get(address, {"env": "work", "file": "pdf"}).status_code == 400
    monkeypatch.setattr(exports, "SHEET_ROWS", 1)
    with pytest.raises(ApplicationError, match="totals has 2 rows, and Excel takes 1"):
        snapshot_export(project=shop, environment="work", node="totals", ending="xlsx")


def test_an_older_snapshot_is_downloaded(shop, owner, inline, client_of):
    build(shop, owner, inline)
    older = pointers_get(project=shop, environment="work")["totals"]
    edit(shop, owner, "SUM(amount)", "SUM(amount) * 2")
    build(shop, owner, inline)
    client, address = client_of(owner), reverse("api:runs:node-export", args=["shop", "totals"])
    response = client.get(address, {"env": "work", "snapshot": older})
    content = b"".join(response.streaming_content)
    assert set(pl.read_parquet(content).iter_rows()) == {("a", 4.0), ("b", 2.0)}
    assert response["Content-Disposition"] == f'attachment; filename="totals-{older}.parquet"'
    assert client.get(address, {"env": "prod", "snapshot": older}).status_code == 404


ROWS = pl.LazyFrame(
    {
        "text": ["=1+1", 'a "b", c', None],
        "tags": [["x", "y"], [], None],
        "part": [{"n": 1}, {"n": 2}, None],
        "raw": [b"hi", b"", None],
        "day": [date(2026, 1, 2), None, None],
        "seen": [datetime(2026, 1, 2, 3, 4, 5), None, None],
        "share": [0.5, float("inf"), None],
    }
)


def test_a_csv_file_holds_nested_values_as_json():
    content = b"".join(csv_chunks(flat(ROWS))).decode().splitlines()
    assert content[0] == "text,tags,part,raw,day,seen,share"
    assert content[1] == '=1+1,"[""x"",""y""]","{""n"":1}",aGk=,2026-01-02,2026-01-02T03:04:05.000000,0.5'
    assert len(content) == 4
    assert b"".join(csv_chunks(ROWS.select("text").clear())) == b"text\n"


def test_a_csv_file_for_excel_is_written_as_excel_reads_it():
    content = b"".join(csv_chunks(flat(ROWS), decimal_comma=True))
    # Excel takes a file without this mark for one in the encoding of Windows.
    assert content.startswith(b"\xef\xbb\xbftext;tags")
    line = content.decode("utf-8-sig").splitlines()[1]
    assert line.endswith(";2026-01-02;2026-01-02 03:04:05;0,5")
    assert content.count(b"\xef\xbb\xbf") == 1


def test_an_excel_file_has_wide_columns_and_a_filter():
    rows = pl.LazyFrame({"id": [1, 2], "a long name": ["x", "y"], "note": ["short", "w" * 200]})
    book = zipfile.ZipFile(io.BytesIO(b"".join(xlsx_chunks(frame=rows, name="rows"))))
    sheet = book.read("xl/worksheets/sheet1.xml").decode()
    assert '<autoFilter ref="A1:C3"/>' in sheet
    widths = [float(width) for width in re.findall(r'<col [^>]*width="([\d.]+)"', sheet)]
    assert [round(width) for width in widths] == [6, 15, 61]


def test_an_excel_file_keeps_text_as_text():
    book = zipfile.ZipFile(io.BytesIO(b"".join(xlsx_chunks(frame=flat(ROWS), name="rows"))))
    sheet = book.read("xl/worksheets/sheet1.xml").decode()
    assert "<f>" not in sheet.replace("<f>1/0</f>", "")
    assert "=1+1" in sheet
    assert "yyyy-mm-dd hh:mm:ss" in book.read("xl/styles.xml").decode()
