import json
import re
from base64 import b64encode
from collections.abc import Generator
from contextlib import closing
from pathlib import PurePosixPath
from typing import Any, ClassVar, Literal, Self
from urllib.parse import quote

import httpx
import polars as pl
from pydantic import Field, field_validator, model_validator

from datenstrecke.engine.connections.base import BaseConnection, Entry
from datenstrecke.engine.connections.formats import Format, format_known, format_of
from datenstrecke.engine.connections.pages import Page
from datenstrecke.engine.connections.place import Place
from datenstrecke.engine.connections.request import Request
from datenstrecke.engine.connections.tree import rows_pick, tree_has
from datenstrecke.engine.connections.web import ATTEMPTS, PASSING, Answer, SignedTransport, Web
from datenstrecke.engine.errors import DefinitionError, StepError

PREVIEW_PAGES = 10
KINDS = {"text/csv": "csv", "application/x-ndjson": "ndjson", "application/jsonl": "ndjson"}
"""The formats that the header `Content-Type` tells apart. Anything else counts as JSON."""


class Rest(BaseConnection):
    """A web service that answers with JSON or CSV, or files that have an address."""

    secrets: ClassVar[tuple[str, ...]] = ("key", "token", "password")
    type: Literal["rest"] = "rest"
    url: str = Field(description="What every address starts with, such as https://api.example.com/v2")
    sign_in: Literal["none", "header", "query", "bearer", "basic"] = Field(
        default="none", description="A key in a header or in the query, a bearer token, or a user with a password"
    )
    key_name: str = Field(default="", description="The header or the parameter for the key, such as X-API-Key")
    key: str = Field(default="", description="The key of the service")
    token: str = Field(default="", description="The bearer token")
    user: str = ""
    password: str = ""
    headers: dict[str, str] = Field(default={}, description="Sent with every request. A secret belongs in the sign-in")
    timeout: int = Field(default=60, ge=1, description="Seconds that one answer may take")

    @field_validator("url")
    @classmethod
    def url_plain(cls, url: str) -> str:
        try:
            found = httpx.URL(url.strip())
        except httpx.InvalidURL as error:
            raise ValueError(f"This is no address: {error}") from error
        if found.scheme not in ("http", "https") or not found.host:
            raise ValueError("Give an address that starts with https:// or http://")
        if found.userinfo or found.query:
            raise ValueError(
                "The address is shown to everybody. The user, the password or the key belong in the sign-in"
            )
        return url.strip().rstrip("/")

    @model_validator(mode="after")
    def sign_in_complete(self) -> Self:
        needed = {"header": ("key_name", "key"), "query": ("key_name", "key"), "bearer": ("token",), "basic": ("user",)}
        missing = [name for name in needed.get(self.sign_in, ()) if not getattr(self, name)]
        if missing:
            raise ValueError(f"The sign-in {self.sign_in} needs {' and '.join(missing)}")
        return self

    def identity(self) -> str:
        return self.url

    # -------------------------------------------------------------- the sign-in

    def signature(self) -> tuple[dict[str, str], dict[str, str]]:
        """The headers and the parameters that sign in."""
        match self.sign_in:
            case "none":
                return {}, {}
            case "header":
                return {self.key_name: self.key.strip()}, {}
            case "query":
                return {}, {self.key_name: self.key.strip()}
            case "bearer":
                return {"Authorization": f"Bearer {self.token.strip()}"}, {}
            case "basic":
                return {"Authorization": f"Basic {self.pair}"}, {}

    @property
    def pair(self) -> str:
        return b64encode(f"{self.user}:{self.password}".encode()).decode()

    def hidden(self, text: str) -> str:
        """A text of the service without the secrets that it repeats."""
        known = [secret.strip() for secret in (self.key, self.token, self.password) if secret.strip()]
        for secret in [*known, *(quote(secret, safe="") for secret in known), self.pair]:
            text = text.replace(secret, "•••")
        return text

    # -------------------------------------------------------------- one question

    def address(self, request: Request, more: dict[str, Any]) -> httpx.URL:
        path, _, text = request.path.lstrip("/").partition("?")
        if ".." in PurePosixPath(path).parts or re.match(r"\w+:", path):
            raise DefinitionError(f"{path} must come after the address of the connection", field="request.path")
        url = httpx.URL(f"{self.url}/{path}" if path else self.url)
        query = httpx.QueryParams(text)
        params = {**{name: query.get_list(name) for name in query}, **request.params, **more}
        return url.copy_merge_params({name: value for name, value in params.items() if value is not None})

    def web(self, attempts: int = ATTEMPTS) -> Web:
        transport = SignedTransport(httpx.URL(self.url), *self.signature())
        client = httpx.Client(
            transport=transport, headers=self.headers, timeout=self.timeout, follow_redirects=True, max_redirects=10
        )
        return Web(client, self.timeout, attempts)

    def excerpt(self, answer: Answer) -> str:
        return self.hidden(" ".join(answer.content[:4000].decode(errors="replace").split()))[:200]

    def accept(self, answer: Answer) -> None:
        """A refusal as an error that says what to change, or as one that is worth another try."""
        if answer.ok:
            return
        text = f"{answer.url} answered {answer.status} {answer.reason}: {self.excerpt(answer)}".rstrip(": ")
        if answer.status in PASSING:
            raise ConnectionError(text)
        if answer.status == 401:
            away = answer.url.netloc != httpx.URL(self.url).netloc or answer.url.scheme != httpx.URL(self.url).scheme
            advice = "Use this address in the connection, which signs in only there" if away else "Check the sign-in"
            raise DefinitionError(f"{text}. {advice}", field="connection")
        raise DefinitionError(text, field="request")

    def format(self, answer: Answer, place: Place) -> Format:
        """The format of the dataset, of the file extension, or of the header `Content-Type`."""
        found = format_known(answer.url.path, place.format) or format_of("", KINDS.get(answer.kind, "json"))
        if found.folder:
            raise DefinitionError(f"{found.name} is a folder of files, which no address leads to", field="format")
        return found

    def read(self, answer: Answer, place: Place, request: Request, *, later: bool = False) -> tuple[Any, pl.DataFrame]:
        """The JSON of an answer, if it is JSON, and its rows."""
        found = self.format(answer, place)
        if found.name != "json":
            return None, found.read(answer.content, place.options).collect()
        try:
            body = json.loads(answer.content)
        except ValueError:
            text = f"{answer.url} did not answer with JSON but with {answer.kind or 'something else'}"
            raise DefinitionError(f"{text}: {self.excerpt(answer)}", field="request") from None
        # Some services leave the list out when a page is empty.
        rows = [] if later and not tree_has(body, request.rows) else rows_pick(body, request.rows)
        options: dict[str, Any] = {"infer_schema_length": None, "strict": False, **place.options}
        return body, pl.DataFrame(rows, **options)

    # -------------------------------------------------------------- all pages

    def pages(self, place: Place, attempts: int) -> Generator[pl.DataFrame]:
        """The rows, page by page. Whoever has enough of them stops asking."""
        request = self.request(place)
        ways, count, before = request.pages, 1, pl.DataFrame()
        asked = ways.first() if ways else {}
        url, web = self.address(request, asked), self.web(attempts)
        with web.client:
            while True:
                answer = web.ask(url)
                if ways and ways.counts and count > 1 and answer.status == 404:
                    return
                self.accept(answer)
                body, rows = self.read(answer, place, request, later=count > 1)
                if rows.height and rows.equals(before):
                    message = f"Page {count} is the same as the one before. Does the service know this way to go on?"
                    raise DefinitionError(message, field="request.pages")
                yield rows
                step = ways.next(Page(asked, body, rows.height, answer.next)) if ways else None
                if ways is None or step is None:
                    return
                if count == ways.limit:
                    message = f"There are more than {ways.limit} pages. Ask for larger ones, or raise the limit"
                    raise DefinitionError(message, field="request.pages")
                if isinstance(step, str):
                    url, asked = self.cleaned(answer.url.join(step)), {}
                else:
                    url, asked = self.address(request, step), step
                before, count = rows, count + 1

    def cleaned(self, url: httpx.URL) -> httpx.URL:
        """An address that the service gave, without the key in it. The key is added below everything that is logged."""
        return url.copy_remove_param(self.key_name) if self.sign_in == "query" else url

    def request(self, place: Place) -> Request:
        if place.request is None:
            raise DefinitionError("A rest connection takes a request", field="connection")
        return place.request

    def scan(self, place: Place) -> pl.LazyFrame:
        return joined(list(self.pages(place, ATTEMPTS)))

    def head(self, place: Place, rows: int) -> pl.LazyFrame:
        """From the first pages, and at once or not at all: somebody is waiting for it."""
        found: list[pl.DataFrame] = []
        with closing(self.pages(place, 1)) as pages:
            for page in pages:
                found.append(page)
                if sum(part.height for part in found) >= rows or len(found) == PREVIEW_PAGES:
                    break
        return joined(found).head(rows)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        raise DefinitionError("A rest connection can only be read", field="connection")

    def tells(self, place: Place) -> bool:
        """A file tells when it changed. What else a service has nobody knows without asking for all of it."""
        request = place.request
        if request is None or request.pages or place.refresh != "always":
            return False
        return format_known(request.path.partition("?")[0] or httpx.URL(self.url).path) is not None

    def state(self, place: Place) -> str:
        url = self.address(self.request(place), {})
        if not self.tells(place):
            return ""
        with (web := self.web(1)).client:
            try:
                answer = web.ask(url, "HEAD")
            except ConnectionError:
                return ""
        return (answer.headers.get("etag") or answer.headers.get("last-modified", "")) if answer.ok else ""

    def browse(self, prefix: str = "") -> list[Entry]:
        """Nothing, because a service has no list of what it knows. An error when it does not let us in."""
        with (web := self.web(1)).client:
            answer = web.ask(self.url)
        if answer.status == 401 or answer.status in PASSING:
            self.accept(answer)
        return []


def joined(pages: list[pl.DataFrame]) -> pl.LazyFrame:
    """One table. A column has the type that holds the values of all pages."""
    # An empty page says nothing about types, and one without columns has nothing to give at all.
    filled = [page for page in pages if page.height] or [page for page in pages if page.width][:1]
    if not filled:
        raise StepError("The answer has no rows, so nobody can tell its columns")
    return pl.concat(filled, how="diagonal_relaxed").lazy()
