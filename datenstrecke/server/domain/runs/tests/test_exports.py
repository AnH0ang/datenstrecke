import io
import zipfile
from datetime import date, datetime

import polars as pl

from datenstrecke.server.domain.runs.queries import exports
from datenstrecke.server.domain.runs.queries.exports import csv_chunks, flat, xlsx_chunks
from datenstrecke.server.tests.client import reason
from datenstrecke.server.tests.work import build

DATA = "/projects/shop/nodes/totals/data?env=work"


async def test_nothing_is_exported_before_the_first_build(shop, owner, client_of):
    assert reason(await (await client_of(owner)).get(DATA)) == (400, "totals has no rows in work")


async def test_a_snapshot_is_downloaded_in_each_format(shop, owner, inline, client_of, db_session, monkeypatch):
    await build(db_session, shop, owner, inline)
    client, rows = await client_of(owner), {("a", 4.0), ("b", 2.0)}
    response = await client.get(DATA)
    assert set(pl.read_parquet(response.content).iter_rows()) == rows
    assert response.headers["Content-Disposition"] == 'attachment; filename="totals.parquet"'
    response = await client.get(f"{DATA}&file=csv")
    assert set(pl.read_csv(response.content).iter_rows()) == rows
    assert response.headers["Content-Disposition"] == 'attachment; filename="totals.csv"'
    assert response.headers["Content-Type"] == "text/csv; charset=utf-8"
    response = await client.get(f"{DATA}&file=xlsx")
    assert "xl/worksheets/sheet1.xml" in zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert (await client.get(f"{DATA}&file=pdf")).status_code == 400
    monkeypatch.setattr(exports, "SHEET_ROWS", 1)
    refused = await client.get(f"{DATA}&file=xlsx")
    assert reason(refused)[1].startswith("totals has 2 rows, and Excel takes 1")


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


def test_an_excel_file_keeps_text_as_text():
    book = zipfile.ZipFile(io.BytesIO(b"".join(xlsx_chunks(flat(ROWS), "rows"))))
    sheet = book.read("xl/worksheets/sheet1.xml").decode()
    assert "<f>" not in sheet.replace("<f>1/0</f>", "")
    assert "=1+1" in sheet
    assert "yyyy-mm-dd hh:mm:ss" in book.read("xl/styles.xml").decode()
