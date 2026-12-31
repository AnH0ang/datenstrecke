"""A stand-in for Google Sheets, with the addresses and the answers that its documentation shows."""

import json
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import cache
from typing import Any
from urllib.parse import parse_qs, unquote

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import jwt

from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import google, google_sheets

ID = "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms"
EMAIL = "etl@acme.iam.gserviceaccount.com"
ZERO = date(1899, 12, 30)


@cache
def keys() -> tuple[str, str]:
    """A private key and its public one, made for the tests."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem, plain = serialization.Encoding.PEM, serialization.NoEncryption()
    public = key.public_key().public_bytes(pem, serialization.PublicFormat.SubjectPublicKeyInfo)
    return key.private_bytes(pem, serialization.PrivateFormat.PKCS8, plain).decode(), public.decode()


def key_file(**given: Any) -> str:
    """The file that Google Cloud gives out for a service account."""
    known = {"type": "service_account", "client_email": EMAIL, "private_key": keys()[0], "private_key_id": "k1"}
    return json.dumps({**known, **given})


@dataclass
class Sheet:
    id: int
    cells: list[list[dict[str, Any]]]
    rows: int = 1000
    columns: int = 26


def typed(value: Any) -> dict[str, Any]:
    """A cell in which somebody has typed a value."""
    if value is None:
        return {}
    if isinstance(value, datetime):
        days, kind = (value - datetime(1899, 12, 30)) / timedelta(days=1), "DATE_TIME"
    elif isinstance(value, date):
        days, kind = (value - ZERO).days, "DATE"
    else:
        name = "boolValue" if isinstance(value, bool) else "stringValue" if isinstance(value, str) else "numberValue"
        return {"userEnteredValue": {name: value}}
    return {
        "userEnteredValue": {"numberValue": days},
        "userEnteredFormat": {"numberFormat": {"type": kind, "pattern": ""}},
    }


@dataclass
class Spreadsheet:
    service: Service
    sheets: dict[str, Sheet] = field(default_factory=dict)
    scopes: list[str] = field(default_factory=list)
    """What each token was asked for."""
    refusal: Any = None
    """An answer in the place of every other one, but the one for a token."""

    @property
    def url(self) -> str:
        return self.service.url

    def put(self, name: str, *rows: list[Any], **size: int) -> None:
        cells = [[typed(value) for value in row] for row in rows]
        self.sheets[name] = Sheet(len(self.sheets), cells, **size)

    def asked(self, end: str) -> int:
        return sum(unquote(path).endswith(end) for _, path, _, _ in self.service.asked)

    # ---------------------------------------------------------------- answers

    def answer(self, path: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
        if path == "/v1/token":
            return self.token()
        granted = headers.get("authorization", "")
        if granted not in {f"Bearer tok-hush-{index}" for index in range(len(self.scopes))}:
            return self.error(401, f"Request had invalid authentication credentials: {granted}")
        if self.refusal:
            return self.refusal
        place = unquote(path).removeprefix("/v1/spreadsheets/")
        if not place.startswith(ID):
            return self.error(404, "Requested entity was not found.")
        if place == f"{ID}:batchUpdate":
            return self.change(self.scopes[int(granted.rpartition("-")[2])])
        if place == ID:
            return {"sheets": [{"properties": self.properties(name)} for name in self.sheets]}
        return self.values(place.removeprefix(f"{ID}/values/"), params)

    def error(self, status: int, message: str) -> Any:
        return status, {"error": {"code": status, "message": message, "status": "REFUSED"}}, {}

    def token(self) -> Any:
        form = {name: values[0] for name, values in parse_qs(self.service.bodies[-1].decode()).items()}
        assert form["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
        try:
            claims = jwt.decode(form["assertion"], certs=keys()[1], audience=f"{self.url}/token")
        except ValueError:
            return 400, {"error": "invalid_grant", "error_description": f"Bad letter {form['assertion']}"}, {}
        assert claims["iss"] == EMAIL
        self.scopes.append(claims["scope"])
        return {"access_token": f"tok-hush-{len(self.scopes) - 1}", "expires_in": 3599, "token_type": "Bearer"}

    def properties(self, name: str) -> dict[str, Any]:
        sheet = self.sheets[name]
        grid = {"rowCount": sheet.rows, "columnCount": sheet.columns}
        return {"sheetId": sheet.id, "title": name, "sheetType": "GRID", "gridProperties": grid}

    def values(self, area: str, params: dict[str, Any]) -> Any:
        name, _, part = area.partition("!") if area.endswith("!1:1") else (area, "", "")
        name = name.strip("'").replace("''", "'")
        if name not in self.sheets:
            return self.error(400, f"Unable to parse range: {area}")
        assert params["valueRenderOption"] == "UNFORMATTED_VALUE"
        cells = self.sheets[name].cells[: 1 if part else None]
        rows = [[self.shown(cell, params["dateTimeRenderOption"]) for cell in row] for row in cells]
        for row in rows:
            while row and row[-1] == "":
                row.pop()
        while rows and not rows[-1]:
            rows.pop()
        return {"range": area, "majorDimension": "ROWS", **({"values": rows} if rows else {})}

    def shown(self, cell: dict[str, Any], dates: str) -> Any:
        value = next(iter(cell.get("userEnteredValue", {}).values()), "")
        kind = cell.get("userEnteredFormat", {}).get("numberFormat", {}).get("type", "")
        if not kind or dates == "SERIAL_NUMBER":
            return value
        moment = datetime(1899, 12, 30) + timedelta(milliseconds=round(value * 86_400_000))
        # As somebody in Germany sees it.
        return moment.strftime({"DATE": "%d.%m.%Y", "TIME": "%H:%M"}.get(kind, "%d.%m.%Y %H:%M"))

    # ---------------------------------------------------------------- changes

    def change(self, scope: str) -> Any:
        if scope.endswith(".readonly"):
            return self.error(403, "Request had insufficient authentication scopes.")
        for request in json.loads(self.service.bodies[-1])["requests"]:
            ((kind, given),) = request.items()
            if refusal := getattr(self, kind)(given):
                return refusal
        return {"spreadsheetId": ID, "replies": []}

    def sheet(self, number: int) -> Sheet:
        return next(sheet for sheet in self.sheets.values() if sheet.id == number)

    def addSheet(self, given: dict[str, Any]) -> None:
        found = given["properties"]
        assert found["title"] not in self.sheets
        size = found["gridProperties"]
        self.sheets[found["title"]] = Sheet(found["sheetId"], [], size["rowCount"], size["columnCount"])

    def updateSheetProperties(self, given: dict[str, Any]) -> None:
        assert given["fields"] == "gridProperties(rowCount,columnCount)"
        sheet, size = self.sheet(given["properties"]["sheetId"]), given["properties"]["gridProperties"]
        sheet.rows, sheet.columns = size["rowCount"], size["columnCount"]

    def updateCells(self, given: dict[str, Any]) -> Any:
        sheet = self.sheet((given.get("range") or given["start"])["sheetId"])
        first = 0 if "range" in given else given["start"]["rowIndex"]
        if "range" in given:
            sheet.cells = []
        return self.write(sheet, first, given)

    def appendCells(self, given: dict[str, Any]) -> Any:
        sheet = self.sheet(given["sheetId"])
        while sheet.cells and not any(sheet.cells[-1]):
            sheet.cells.pop()
        sheet.rows = max(sheet.rows, len(sheet.cells) + len(given["rows"]))
        return self.write(sheet, len(sheet.cells), given)

    def write(self, sheet: Sheet, first: int, given: dict[str, Any]) -> Any:
        assert given["fields"] == "userEnteredValue,userEnteredFormat.numberFormat"
        rows = [row["values"] for row in given["rows"]]
        if first + len(rows) > sheet.rows or max(map(len, rows)) > sheet.columns:
            return self.error(400, "Attempting to write past the last row or column")
        sheet.cells[first : first + len(rows)] = rows
        return None


@contextmanager
def opened(patch: pytest.MonkeyPatch) -> Generator[Spreadsheet]:
    with serving() as service:
        found = Spreadsheet(service)
        service.answer = found.answer
        patch.setattr(google, "TOKENS", f"{service.url}/token")
        patch.setattr(google_sheets, "SERVICE", f"{service.url}/spreadsheets")
        yield found
