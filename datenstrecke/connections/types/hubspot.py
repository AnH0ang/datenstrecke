import json
from collections.abc import Generator, Mapping
from contextlib import closing, contextmanager
from typing import Any, ClassVar, Literal
from urllib.parse import quote

import polars as pl
from pydantic import Field

from datenstrecke.connections.types.base import Entry
from datenstrecke.connections.types.place import Place
from datenstrecke.connections.types.service import BaseServiceConnection, JsonService, ServiceRefusal
from datenstrecke.connections.types.tree import tree_pick
from datenstrecke.connections.types.web import ATTEMPTS
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.hashing import digest
from datenstrecke.core.messages import suggest

SERVICE = "https://api.hubapi.com"
VERSION = "2026-09"
"""HubSpot names a version of its API by a month, and looks after it for 18 months."""
OBJECTS = {
    "contacts": "0-1",
    "companies": "0-2",
    "deals": "0-3",
    "tickets": "0-5",
    "products": "0-7",
    "line_items": "0-8",
}
"""What every account has, with the ID that is the same in all of them. HubSpot lists what an account has of its own."""
PAGE = 100
"""Records in one answer at most."""
ADDRESS = 4000
"""How long the names of the properties in an address may get. HubSpot refuses one that is too long."""
MOMENT = "%Y-%m-%dT%H:%M:%S%.fZ"


class HubSpot(BaseServiceConnection):
    """The records of a HubSpot account, such as its contacts and deals. They are only read."""

    secrets: ClassVar[tuple[str, ...]] = ("token",)
    tables_are: ClassVar[str] = "an object such as contacts"
    type: Literal["hubspot"] = "hubspot"
    token: str = Field(default="", description="A service key, or the access token of a private app")

    def identity(self) -> str:
        """The key belongs to one account. Its hash tells two of them apart, and nobody gets back from it to the key."""
        return f"hubspot://{digest(self.token.strip())}"

    @contextmanager
    def asking(self, name: str = "", attempts: int = ATTEMPTS) -> Generator[JsonService]:
        """The service, and refusals that say what to do."""
        token = self.token.strip()
        headers = {"Authorization": f"Bearer {token}"}
        with JsonService(SERVICE, headers=headers, secrets=[token], attempts=attempts) as service:
            try:
                yield service
            except ServiceRefusal as refusal:
                raise explained(refusal, name) from None

    def pages(self, name: str, limit: int, attempts: int) -> Generator[pl.DataFrame]:
        """The records, page by page. Whoever has enough of them stops asking."""
        with self.asking(name, attempts) as service:
            place = quote(OBJECTS.get(name, name), safe="")
            try:
                found = service.ask(f"crm/properties/{VERSION}/{place}")["results"]
            except ServiceRefusal as refusal:
                if refusal.status not in (400, 404) or name in (known := self.objects(service)):
                    raise
                message = f"HubSpot has no object {name}{suggest(name, known, f'. It has {", ".join(known)}')}"
                raise DefinitionError(message, field="table", code="missing_source") from None
            # The ID has a column of its own, as a text. HubSpot has it as `hs_object_id` as well.
            kinds = {item["name"]: item["type"] for item in found if item["name"] != "id"}
            near, far = parted(list(kinds))
            asked, records = {"limit": limit, "properties": ",".join(near)}, f"crm/objects/{VERSION}/{place}"
            while True:
                page = service.ask(records, asked)
                rows = {row["id"]: row["properties"] for row in page["results"]}
                if far and rows:
                    # The rest of the names goes into a body, which can be as long as it has to be.
                    body = {"properties": far, "propertiesWithHistory": [], "inputs": [{"id": key} for key in rows]}
                    more = service.ask(f"{records}/batch/read", method="POST", body=body)["results"]
                    # A record that is missing there was deleted a moment ago.
                    rows = {row["id"]: {**rows[row["id"]], **row["properties"]} for row in more}
                yield records_read(rows, kinds)
                after = tree_pick(page, "paging.next.after")
                if not after:
                    return
                asked = {**asked, "after": after}

    def scan(self, place: Place) -> pl.LazyFrame:
        return pl.concat(list(self.pages(self.table(place), PAGE, ATTEMPTS))).lazy()

    def head(self, place: Place, rows: int) -> pl.LazyFrame:
        """From the first page, and at once or not at all: somebody is waiting for it."""
        with closing(self.pages(self.table(place), min(max(rows, 1), PAGE), 1)) as pages:
            return next(pages).lazy().head(rows)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        raise DefinitionError("A hubspot connection can only be read", field="connection")

    def objects(self, service: JsonService) -> dict[str, str]:
        """What a dataset can name, with the name that people know it by."""
        details = ("includePropertyDefinitions", "includeAssociationDefinitions", "includeAuditMetadata")
        try:
            own = service.ask(f"crm-object-schemas/{VERSION}/schemas", dict.fromkeys(details, "false"))["results"]
        except ServiceRefusal as refusal:
            # Not every account can have objects of its own, and not every key may see them.
            if refusal.status != 403:
                raise
            own = []
        return {**{name: name for name in OBJECTS}, **{item["fullyQualifiedName"]: item["name"] for item in own}}

    def browse(self, prefix: str = "") -> list[Entry]:
        with self.asking(attempts=1) as service:
            found = self.objects(service)
        return [Entry(name=name, path=path, kind="table") for path, name in found.items() if path.startswith(prefix)]


def explained(refusal: ServiceRefusal, name: str) -> DefinitionError:
    if refusal.status == 401:
        return DefinitionError(f"{refusal}. Check the token", field="connection")
    if refusal.status == 403 and name:
        scope = f"crm.objects.{name if name in OBJECTS else 'custom'}.read"
        return DefinitionError(f"{refusal}. The token needs the scope {scope}", field="connection")
    return refusal


def parted(names: list[str]) -> tuple[list[str], list[str]]:
    """As many names as fit into an address, and the others."""
    length = 0
    for index, name in enumerate(names):
        # A comma takes three characters there.
        length += len(name) + 3
        if length > ADDRESS:
            return names[:index], names[index:]
    return names, []


def records_read(rows: Mapping[str, Mapping[str, Any]], kinds: Mapping[str, str]) -> pl.DataFrame:
    """The records with the types that HubSpot has for their properties. Each value comes as a text."""
    columns = {name: [text_of(values.get(name)) for values in rows.values()] for name in kinds}
    frame = pl.DataFrame({"id": list(rows), **columns}, schema=dict.fromkeys(["id", *kinds], pl.String))
    return frame.with_columns(typed(name, kind) for name, kind in kinds.items())


def text_of(value: Any) -> str | None:
    """A property that somebody has emptied holds an empty text."""
    if value in (None, ""):
        return None
    return value if isinstance(value, str) else json.dumps(value)


def typed(name: str, kind: str) -> pl.Expr:
    """A value that does not fit its type is empty, or one of them would hold up all the others."""
    column = pl.col(name)
    match kind:
        case "number":
            return column.cast(pl.Float64, strict=False)
        case "bool":
            return column.replace_strict({"true": True, "false": False}, default=None, return_dtype=pl.Boolean)
        case "date":
            return column.str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False)
        case "datetime":
            return column.str.to_datetime(MOMENT, time_unit="us", strict=False).dt.replace_time_zone("UTC")
    return column
