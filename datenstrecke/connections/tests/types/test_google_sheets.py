"""Tabs of a spreadsheet as tables, against a stand-in for Google inside the test."""

import json
import logging
import sys
import time as clock
from collections.abc import Generator
from datetime import UTC, date, datetime, time
from types import SimpleNamespace
from typing import Any

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.connections.tests.types.spreadsheet import EMAIL, ID, Spreadsheet, key_file, keys, opened
from datenstrecke.connections.types import BaseConnection, Place, google, google_sheets, web
from datenstrecke.connections.types.empty import EmptyAnswer
from datenstrecke.connections.types.google_sheets import GoogleSheets
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.flows.schemas import schema_of
from datenstrecke.projects.tests.folders import Folder

NOON = datetime(2026, 12, 31, 12, 30)


@pytest.fixture
def sheets(monkeypatch: pytest.MonkeyPatch) -> Generator[Spreadsheet]:
    with opened(monkeypatch) as found:
        found.put(
            "Orders",
            ["id", "amount", "day", "at", "paid", "note", ""],
            [1, 1.5, date(2026, 1, 5), NOON, True, "first"],
            [2, 2, date(2026, 2, 5), None, False, None],
            [],
            [3, None, None, NOON, None, "=1+1"],
        )
        yield found


def connection(**given: Any) -> GoogleSheets:
    return GoogleSheets(**{"spreadsheet": ID, "service_account_key": key_file(), **given})


def rows(name: str = "Orders") -> pl.DataFrame:
    return connection().scan(Place(table=name)).collect()


def test_a_tab_is_a_table_with_types(sheets):
    found = rows()
    assert found.schema == {
        "id": pl.Int64,
        "amount": pl.Float64,
        "day": pl.Date,
        "at": pl.Datetime("us"),
        "paid": pl.Boolean,
        "note": pl.String,
    }
    assert found.rows() == [
        (1, 1.5, date(2026, 1, 5), NOON, True, "first"),
        (2, 2.0, date(2026, 2, 5), None, False, None),
        (3, None, None, NOON, None, "=1+1"),
    ]
    assert connection().head(Place(table="Orders"), 1).collect().rows() == found.rows()[:1]
    # Whoever only reads asks for nothing more.
    assert {scope.rpartition("/")[2] for scope in sheets.scopes} == {"spreadsheets.readonly"}


def test_what_is_mixed_is_a_text_as_the_spreadsheet_shows_it(sheets):
    sheets.put("Mixed", ["a", "b", 2026, "empty"], [1, date(2026, 1, 5), 0.25], ["x", 7, 1], [True, "#N/A", "#DIV/0!"])
    found = rows("Mixed")
    assert found.columns == ["a", "b", "2026", "empty"]
    assert found["a"].to_list() == ["1", "x", "TRUE"]
    assert found["b"].to_list() == ["05.01.2026", "7", None]
    # A formula that has failed has no value, and does not turn a column of numbers into texts.
    assert found["2026"].to_list() == [0.25, 1.0, None]
    assert found["empty"].dtype == pl.Null


@pytest.mark.parametrize(
    ("cells", "message"),
    [
        ([["id", "x", "id"], [1]], r"The columns A and C of the tab T are both called id"),
        ([["id", None, "x"], [1, 2, 3]], r"Column B of the tab T has values, but no name in the first row"),
        ([["id"], [1] * 28], r"Column B of the tab T has values, but no name"),
        ([[], ["id"], [1]], r"Column A of the tab T has values, but no name"),
    ],
)
def test_a_column_needs_a_name_of_its_own(sheets, cells, message):
    sheets.put("T", *cells)
    with pytest.raises(DefinitionError, match=message) as failed:
        rows("T")
    assert failed.value.field == "table"


def test_a_tab_without_rows_says_which_columns_it_has(sheets):
    sheets.put("Header", ["id", "day"])
    sheets.put("Nothing")
    for name, columns in (("Header", ["id", "day"]), ("Nothing", [])):
        with pytest.raises(EmptyAnswer) as empty:
            rows(name)
        assert empty.value.header.names() == columns


def test_the_tabs_are_listed_and_a_wrong_one_is_named(sheets):
    sheets.put("Bob's A1", ["id"], [1])
    assert [(entry.path, entry.kind) for entry in connection().browse()] == [
        ("Orders", "table"),
        ("Bob's A1", "table"),
    ]
    assert rows("Bob's A1").height == 1
    with pytest.raises(DefinitionError, match=r"has no tab Order\. Did you mean Orders\?") as missing:
        rows("Order")
    assert (missing.value.field, missing.value.code) == ("table", "missing_source")
    for given, field in (({"query": "SELECT 1"}, "query"), ({"table": "Orders", "options": {"a": 1}}, "options")):
        with pytest.raises(DefinitionError, match="A google_sheets connection takes") as refused:
            connection().scan(Place(**given))
        assert refused.value.field == field


TABLE = pl.DataFrame(
    {
        "id": [1, 2],
        "long": [2**60 + 1, None],
        "amount": [1.5, float("nan")],
        "day": [date(2026, 1, 5), None],
        "at": [datetime(2026, 1, 5, 6, 7, 8, tzinfo=UTC), None],
        "time": [time(23, 59, 59), time(0, 0)],
        "ok": [True, None],
        "note": ["=SUM(A1)", ""],
    }
)


def test_a_tab_is_replaced_and_read_back(sheets):
    connection().sink(TABLE.lazy(), Place(table="Orders"))
    found = rows()
    assert found.to_dicts() == [
        {
            "id": 1,
            # A number in a cell has 15 digits. A longer one stays whole as a text.
            "long": str(2**60 + 1),
            "amount": 1.5,
            "day": date(2026, 1, 5),
            "at": datetime(2026, 1, 5, 6, 7, 8),
            "time": time(23, 59, 59),
            "ok": True,
            "note": "=SUM(A1)",
        },
        {**dict.fromkeys(TABLE.columns), "id": 2, "time": time(0, 0)},
    ]
    assert sheets.scopes[-1].endswith("/spreadsheets.readonly")
    assert any(scope.endswith("/spreadsheets") for scope in sheets.scopes)


def test_a_new_tab_is_made_and_a_small_one_grows(sheets, monkeypatch):
    monkeypatch.setattr(google_sheets, "BATCH", 6)
    many = pl.DataFrame({"id": range(10), "b": range(10)})
    sheets.put("Small", ["x", "y", "z"], [1, 2, 3], rows=2, columns=1)
    for name in ("New", "Small"):
        connection().sink(many.lazy(), Place(table=name))
        assert rows(name).equals(many)
    # Three rows at a time, of eleven with the names.
    assert sheets.asked(":batchUpdate") == 8
    assert (sheets.sheets["New"].rows, sheets.sheets["New"].columns) == (11, 2)


def test_rows_are_added_below_the_others_by_the_names_of_their_columns(sheets):
    sheets.put("Log", ["id", None, "note", "extra"], [1, None, "a", "x"])
    place = Place(table="Log", mode="append")
    connection().sink(pl.LazyFrame({"note": ["b"], "id": [2]}), place)
    connection().sink(pl.LazyFrame({"note": [], "id": []}), place)
    assert rows("Log").to_dicts() == [{"id": 1, "note": "a", "extra": "x"}, {"id": 2, "note": "b", "extra": None}]
    assert sheets.asked(":batchUpdate") == 1
    with pytest.raises(DefinitionError, match=r"The tab Log has other columns\. Column nota not found"):
        connection().sink(pl.LazyFrame({"nota": ["b"]}), place)
    # Rows that are added to nothing are the first ones.
    for name in ("Fresh", "Empty"):
        sheets.put("Empty")
        connection().sink(pl.LazyFrame({"id": [1]}), Place(table=name, mode="append"))
        assert rows(name).rows() == [(1,)]


def test_a_tab_without_names_loses_nothing_when_rows_are_added(sheets):
    sheets.put("Free", [], ["typed", "by hand"])
    with pytest.raises(DefinitionError, match="has values, but no names in the first row"):
        connection().sink(pl.LazyFrame({"id": [1]}), Place(table="Free", mode="append"))
    assert len(sheets.sheets["Free"].cells) == 2


@pytest.mark.parametrize("values", [[[1, 2]], [b"a"], [{"a": 1}]])
def test_what_no_cell_holds_is_refused_before_anything_is_written(sheets, values):
    with pytest.raises(DefinitionError, match="No cell of a spreadsheet holds tags"):
        connection().sink(pl.LazyFrame({"tags": values}), Place(table="Orders"))
    with pytest.raises(DefinitionError, match="not merged"):
        connection().sink(TABLE.lazy(), Place(table="Orders", mode="merge", keys=["id"]))
    assert rows().height == 3


def test_rows_are_never_added_twice(sheets, monkeypatch):
    """Nobody knows whether Google has written them when its answer is an error."""
    waits: list[float] = []
    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=waits.append, monotonic=clock.monotonic))
    answer, broken = sheets.answer, [503, 429]

    def failing(path: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
        if path.endswith(":batchUpdate") and broken:
            return sheets.error(broken.pop(0), "Try later")
        return answer(path, params, headers)

    sheets.service.answer = failing
    place, more = Place(table="Orders", mode="append"), pl.LazyFrame({"id": [4]})
    with pytest.raises(StepError, match=r"answered 503 .*Try later\. The request was sent only once"):
        connection().sink(more, place)
    # With this one, Google says that it has done nothing.
    with pytest.raises(ConnectionError, match="answered 429"):
        connection().sink(more, place)
    assert (sheets.asked(":batchUpdate"), waits) == (2, [])
    # What says where its rows belong can be sent again.
    broken[:] = [503, 503]
    connection().sink(more, Place(table="Orders"))
    assert (rows().rows(), waits) == ([(4,)], [2, 4])


@pytest.mark.parametrize(
    ("refusal", "writes", "message"),
    [
        ((403, "The caller does not have permission"), False, f"Share the spreadsheet with {EMAIL} as a viewer"),
        ((403, "The caller does not have permission"), True, f"Share the spreadsheet with {EMAIL} as an editor"),
        ((403, "Google Sheets API has not been used before or it is disabled"), False, "or it is disabled$"),
        ((404, "Requested entity was not found."), False, f"There is no spreadsheet with the ID {ID}"),
        ((400, "This operation is not supported for this document"), False, "is not supported for this document"),
    ],
)
def test_a_refusal_says_what_to_do(sheets, refusal, writes, message):
    sheets.refusal = sheets.error(*refusal)
    with pytest.raises(DefinitionError, match=message) as failed:
        connection().sink(TABLE.lazy(), Place(table="Orders")) if writes else connection().browse()
    assert failed.value.field == "connection"


def test_the_key_is_in_no_error_and_no_log(sheets, caplog):
    caplog.set_level(logging.DEBUG)
    # Google takes only a letter that the right key has signed.
    other = rsa_key()
    with pytest.raises(DefinitionError, match=r"invalid_grant: Bad letter •••\. It gave no token") as wrong:
        connection(service_account_key=key_file(private_key=other)).browse()
    sheets.refusal = (400, f"No {keys()[0]} for tok-hush-0", {})
    with pytest.raises(DefinitionError, match="answered 400") as refused:
        connection().browse()
    found = connection()
    shown = "\n".join([str(wrong.value), str(refused.value), caplog.text, found.identity()])
    assert "hush" not in shown
    assert "eyJ" not in shown
    assert not any(line in shown for key in (other, keys()[0]) for line in key.splitlines()[1:-1])


def rsa_key() -> str:
    keys.cache_clear()
    other = keys()[0]
    keys.cache_clear()
    return other


@pytest.mark.parametrize("key", ["", "{", "[]", "{}", key_file(private_key="none"), '{"client_email": "a"}'])
def test_what_is_no_key_is_refused(key):
    with pytest.raises(DefinitionError, match="This is no key of a service account"):
        connection(service_account_key=key).browse()


def test_a_project_without_google_auth_is_told_what_to_add(sheets, monkeypatch):
    google.google_token_source.cache_clear()
    monkeypatch.setitem(sys.modules, "google.auth", None)
    with pytest.raises(DefinitionError, match=r"needs google-auth\. Add it to the dependencies"):
        connection().browse()


@pytest.mark.parametrize(
    "text",
    [
        ID,
        f" {ID} ",
        f"https://docs.google.com/spreadsheets/d/{ID}/edit?gid=0#gid=0",
        f"https://docs.google.com/spreadsheets/u/1/d/{ID}",
    ],
)
def test_a_link_or_an_id_is_the_same_spreadsheet(text):
    assert connection(spreadsheet=text).identity() == f"google-sheets://{ID}"


@pytest.mark.parametrize(
    "text",
    ["", "Orders", "https://docs.google.com/spreadsheets/d/e/2PACX-1vQ2kq7dT0aaaaaaaaaaa/pubhtml", "https://x.test"],
)
def test_what_is_no_spreadsheet_is_refused(text):
    with pytest.raises(ValidationError, match="Give the link that the browser shows"):
        connection(spreadsheet=text)


def test_the_key_is_a_secret_in_the_schema():
    found = BaseConnection.parse({"type": "google_sheets", "spreadsheet": ID})
    shape = schema_of("connection")["$defs"][type(found).__name__]["properties"]
    assert shape["service_account_key"]["writeOnly"]
    assert shape["service_account_key"]["format"] == "multiline"


def test_a_flow_reads_and_writes_there(sheets, folder: Folder):
    folder.write(
        "connections.yaml",
        f"plan: {{type: google_sheets, spreadsheet: {ID}, service_account_key: {json.dumps(key_file())}}}\n",
    )
    folder.write(
        "flows/main.yaml",
        "datasets:\n  orders: {connection: plan, table: Orders, refresh: 1h}\n"
        "  best: {connection: plan, table: Best}\n"
        "transforms:\n  pick:\n    type: query\n    inputs: {data: orders}\n    outputs: {data: best}\n"
        "    ops:\n      - limit: 2\n",
    )
    assert folder.check().diagnostics == []
    assert folder.build() == {"orders": "built", "pick": "built"}
    assert rows("Best")["id"].to_list() == [1, 2]
    # After a build, a check looks at the snapshot. Google counts how often it is asked.
    before = len(sheets.service.asked)
    assert folder.check().diagnostics == []
    assert len(sheets.service.asked) == before
