import re
from collections.abc import Generator
from contextlib import contextmanager
from itertools import batched, chain
from secrets import randbelow
from typing import Any, ClassVar, Literal, NamedTuple
from urllib.parse import quote

import polars as pl
from pydantic import Field, field_validator

from datenstrecke.connections.types.base import Entry
from datenstrecke.connections.types.cells import Cell, cells_header, cells_read, cells_write, names_read
from datenstrecke.connections.types.fields import Multiline
from datenstrecke.connections.types.google import ServiceAccount
from datenstrecke.connections.types.place import Place
from datenstrecke.connections.types.service import BaseServiceConnection, JsonService, ServiceRefusal
from datenstrecke.connections.types.web import ATTEMPTS
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing, suggest

SERVICE = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/spreadsheets"
TIMEOUT = 180
"""Seconds. Google works on one request for so long at most."""
BATCH = 50_000
"""Cells in one request. Google advises to keep a request below 2 MB."""
WRITTEN = "userEnteredValue,userEnteredFormat.numberFormat"
"""What of a cell is written. Its colours and its font stay."""
NUMBERS, TEXTS = "SERIAL_NUMBER", "FORMATTED_STRING"
"""How Google answers with dates."""


class Tab(NamedTuple):
    id: int
    rows: int
    columns: int


class GoogleSheets(BaseServiceConnection):
    """A spreadsheet in Google Sheets. Each of its tabs is a table."""

    secrets: ClassVar[tuple[str, ...]] = ("service_account_key",)
    tuning: ClassVar[tuple[str, ...]] = ("spreadsheet",)
    tables_are: ClassVar[str] = "the name of a tab"
    type: Literal["google_sheets"] = "google_sheets"
    spreadsheet: str = Field(description="The link to the spreadsheet, or its ID")
    service_account_key: Multiline = Field(
        default="",
        description="The JSON key of a service account. Share the spreadsheet with the client_email that is in it",
    )

    @field_validator("spreadsheet")
    @classmethod
    def spreadsheet_id(cls, spreadsheet: str) -> str:
        """The ID out of a link, which can go on with the tab that was open."""
        found = re.search(r"/spreadsheets/(?:u/\d+/)?d/(?!e/)([\w-]+)", spreadsheet)
        name = found[1] if found else spreadsheet.strip()
        if re.fullmatch(r"[\w-]{20,}", name):
            return name
        raise ValueError("Give the link that the browser shows for the spreadsheet, or the ID that is in it")

    def identity(self) -> str:
        return f"google-sheets://{self.spreadsheet}"

    @contextmanager
    def asking(self, *, writes: bool = False, attempts: int = ATTEMPTS) -> Generator[JsonService]:
        """The service with the smallest right that it takes, and refusals that say what to do."""
        account = ServiceAccount.read(self.service_account_key)
        tokens = account.tokens(SCOPE if writes else f"{SCOPE}.readonly", TIMEOUT)
        with JsonService(SERVICE, tokens=tokens, timeout=TIMEOUT, attempts=attempts) as service:
            try:
                yield service
            except ServiceRefusal as refusal:
                raise self.explained(refusal, account.email, writes=writes) from None

    def explained(self, refusal: ServiceRefusal, email: str, *, writes: bool) -> DefinitionError:
        if refusal.status == 404:
            message = f"There is no spreadsheet with the ID {self.spreadsheet}"
            return DefinitionError(message, field="connection")
        # Google says itself where to turn on its API, if that is what is missing.
        if refusal.status == 403 and "disabled" not in refusal.message:
            role = "an editor" if writes else "a viewer"
            return DefinitionError(f"{refusal}. Share the spreadsheet with {email} as {role}", field="connection")
        return refusal

    # ------------------------------------------------------------------ reading

    def tabs(self, service: JsonService) -> dict[str, Tab]:
        """The tabs that have cells. A chart can have one of its own."""
        fields = "sheets.properties(sheetId,title,sheetType,gridProperties(rowCount,columnCount))"
        found = [sheet["properties"] for sheet in service.ask(self.spreadsheet, {"fields": fields}).get("sheets", [])]
        return {
            tab["title"]: Tab(tab["sheetId"], tab["gridProperties"]["rowCount"], tab["gridProperties"]["columnCount"])
            for tab in found
            if tab.get("sheetType", "GRID") == "GRID"
        }

    def values(self, service: JsonService, area: str, dates: str) -> list[list[Any]]:
        """The cells of an area as they were calculated, without the empty ones at the end of a row and of the area."""
        ways = {"valueRenderOption": "UNFORMATTED_VALUE", "dateTimeRenderOption": dates}
        return service.ask(f"{self.spreadsheet}/values/{quote(area, safe='')}", ways).get("values", [])

    def scan(self, place: Place) -> pl.LazyFrame:
        name = self.table(place)
        with self.asking() as service:
            try:
                # Only the difference between the two says which numbers are dates.
                values, shown = (self.values(service, quoted(name), dates) for dates in (NUMBERS, TEXTS))
            except ServiceRefusal as refusal:
                if refusal.status != 400 or name in (tabs := self.tabs(service)):
                    raise
                message = f"The spreadsheet has no tab {name}{suggest(name, tabs)}"
                raise DefinitionError(message, field="table", code="missing_source") from None
        return cells_read(name, values, shown).lazy()

    def browse(self, prefix: str = "") -> list[Entry]:
        with self.asking(attempts=1) as service:
            return [Entry(name=name, path=name, kind="table") for name in self.tabs(service) if name.startswith(prefix)]

    # ------------------------------------------------------------------ writing

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        name = self.table(place)
        if place.mode == "merge":
            raise DefinitionError("A tab of a spreadsheet can be replaced or appended to, not merged", field="mode")
        rows = frame.collect()
        with self.asking(writes=True) as service:
            tab = self.tabs(service).get(name)
            header = self.header(service, name) if tab and place.mode == "append" else []
            if tab and header:
                self.append(service, tab, fitted(name, rows, header))
            else:
                self.replace(service, name, tab, rows)

    def header(self, service: JsonService, name: str) -> list[Any]:
        """The first row. Without one, the tab has to be empty, because rows that are added need their columns."""
        first = self.values(service, f"{quoted(name)}!1:1", TEXTS)
        if not first and self.values(service, quoted(name), TEXTS):
            raise DefinitionError(f"The tab {name} has values, but no names in the first row", field="table")
        return first[0] if first else []

    def append(self, service: JsonService, tab: Tab, rows: pl.DataFrame) -> None:
        """All of it in one request. Google does everything in it or nothing, so no rows are there twice."""
        if rows.height:
            cells = {"sheetId": tab.id, "rows": list(cells_write(rows)), "fields": WRITTEN}
            self.change(service, [{"appendCells": cells}], again=False)

    def replace(self, service: JsonService, name: str, tab: Tab | None, rows: pl.DataFrame) -> None:
        """The first request empties the tab and brings the first rows. The others say where their rows belong, so
        that nothing goes wrong when one of them has to be sent again."""
        needed = Tab(tab.id if tab else randbelow(2**31 - 1), rows.height + 1, max(rows.width, 1))
        lines, height = chain([cells_header(rows.columns)], cells_write(rows)), max(BATCH // needed.columns, 1)
        for index, part in enumerate(batched(lines, height)):
            changes, area = room_make(name, tab, needed), {"range": {"sheetId": needed.id}}
            if index:
                changes, area = [], {"start": {"sheetId": needed.id, "rowIndex": index * height}}
            self.change(service, [*changes, {"updateCells": {**area, "rows": part, "fields": WRITTEN}}])

    def change(self, service: JsonService, changes: list[dict[str, Any]], *, again: bool = True) -> None:
        service.ask(f"{self.spreadsheet}:batchUpdate", method="POST", body={"requests": changes}, again=again)


def quoted(name: str) -> str:
    """The name of a tab as a formula has it. Without the quotes, A1 would be a cell."""
    return f"'{name.replace("'", "''")}'"


def room_make(name: str, tab: Tab | None, needed: Tab) -> list[dict[str, Any]]:
    """What has to happen before the rows fit in. A tab never gets smaller, because more can be in it than rows."""
    rows, columns = max(tab.rows if tab else 0, needed.rows), max(tab.columns if tab else 0, needed.columns)
    size = {"sheetId": needed.id, "gridProperties": {"rowCount": rows, "columnCount": columns}}
    if tab is None:
        return [{"addSheet": {"properties": {"title": name, **size}}}]
    if (rows, columns) == (tab.rows, tab.columns):
        return []
    return [{"updateSheetProperties": {"properties": size, "fields": "gridProperties(rowCount,columnCount)"}}]


def fitted(name: str, rows: pl.DataFrame, header: list[Any]) -> pl.DataFrame:
    """The columns where the tab has them. One that is missing in the rows stays empty."""
    names = names_read(name, [Cell(text, text) for text in header], [[] for _ in header])
    for column in rows.columns:
        if column not in names.values():
            message = f"The tab {name} has other columns. {column_missing(column, names.values())}"
            raise DefinitionError(message, field="table")
    empty = pl.Series([None] * rows.height)
    places = [rows[names[index]] if names.get(index) in rows.columns else empty for index in range(len(header))]
    return pl.DataFrame([values.alias(str(index)) for index, values in enumerate(places)])
