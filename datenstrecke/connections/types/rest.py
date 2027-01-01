import json
import re
from base64 import b64encode
from collections.abc import Generator
from contextlib import closing
from typing import Any, ClassVar, Literal, Self

import httpx
import polars as pl
from pydantic import Field, ValidationInfo, field_validator, model_validator

from datenstrecke.connections.types.base import BaseConnection, Entry
from datenstrecke.connections.types.empty import EmptyAnswer
from datenstrecke.connections.types.file_format import Format
from datenstrecke.connections.types.formats import format_known, format_of
from datenstrecke.connections.types.hiding import blanked
from datenstrecke.connections.types.inside import leaves
from datenstrecke.connections.types.pages import Page
from datenstrecke.connections.types.pages.base import Params
from datenstrecke.connections.types.place import Place
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.tokens import TokenSource, token_source
from datenstrecke.connections.types.tree import complains, rows_pick, tree_has, tree_pick
from datenstrecke.connections.types.web import (
    ATTEMPTS,
    ONCE,
    PASSING,
    Answer,
    Question,
    SignedTransport,
    Web,
    address_check,
)
from datenstrecke.core.exceptions import DefinitionError, StepError

PREVIEW_PAGES = 10
KINDS = {"text/csv": "csv", "application/x-ndjson": "ndjson", "application/jsonl": "ndjson"}
"""The formats that the header `Content-Type` tells apart. Anything else counts as JSON."""
ENCODINGS = {"json": "application/json", "form": "application/x-www-form-urlencoded"}


class Rest(BaseConnection):
    """A web service that answers with JSON or CSV, or files that have an address."""

    secrets: ClassVar[tuple[str, ...]] = ("key", "token", "password", "client_secret")
    tuning: ClassVar[tuple[str, ...]] = ("sign_in", "key_name", "user", "client_id", "scope", "allow_post", "timeout")
    type: Literal["rest"] = "rest"
    url: str = Field(description="What every address starts with, such as https://api.example.com/v2")
    sign_in: Literal["none", "header", "query", "bearer", "basic", "oauth"] = Field(
        default="none",
        description="A key in a header or in the query, a bearer token, a user with a password, or OAuth 2.0",
    )
    key_name: str = Field(default="", description="The header or the parameter for the key, such as X-API-Key")
    key: str = Field(default="", description="The key of the service")
    token: str = Field(default="", description="The bearer token")
    user: str = ""
    password: str = ""
    token_url: str = Field(default="", description="Where OAuth hands out tokens, such as https://example.com/token")
    client_id: str = Field(default="", description="The ID that the service gave to this client")
    client_secret: str = Field(default="", description="The secret that belongs to the ID")
    scope: str = Field(default="", description="What the token is for. Several are parted by a space")
    headers: dict[str, str] = Field(default={}, description="Sent with every request. A secret belongs in the sign-in")
    allow_post: bool = Field(
        default=False, description="Whether a build may send a POST, which can change something in the service"
    )
    timeout: int = Field(default=60, ge=1, description="Seconds that one answer may take")

    @field_validator("url", "token_url")
    @classmethod
    def url_plain(cls, url: str, info: ValidationInfo) -> str:
        if info.field_name == "token_url" and not url.strip():
            return ""
        return address_check(url)

    @model_validator(mode="after")
    def sign_in_complete(self) -> Self:
        needed = {
            "header": ("key_name", "key"),
            "query": ("key_name", "key"),
            "bearer": ("token",),
            "basic": ("user",),
            "oauth": ("token_url", "client_id", "client_secret"),
        }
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
            # The token of OAuth is only known when a question is sent.
            case "none" | "oauth":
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

    def tokens(self) -> TokenSource | None:
        if self.sign_in != "oauth":
            return None
        return token_source(self.token_url, self.client_id, self.client_secret.strip(), self.scope, self.timeout)

    def hidden(self, text: str) -> str:
        """A text of the service without the secrets that it repeats."""
        return blanked(text, self.known())

    def known(self) -> list[str]:
        """Everything that nobody may read."""
        tokens = self.tokens()
        given = [secret.strip() for secret in (self.key, self.token, self.password, self.client_secret)]
        return [*given, self.pair, *([tokens.pair, *tokens.issued] if tokens else [])]

    # -------------------------------------------------------------- one question

    def address(self, request: Request, more: dict[str, Any]) -> httpx.URL:
        path, _, text = request.path.lstrip("/").partition("?")
        if leaves(path) or re.match(r"\w+:", path):
            raise DefinitionError(f"{path} must come after the address of the connection", field="request.path")
        url = httpx.URL(f"{self.url}/{path}" if path else self.url)
        query = httpx.QueryParams(text)
        params = {**{name: query.get_list(name) for name in query}, **request.params, **more}
        return url.copy_merge_params({name: value for name, value in params.items() if value is not None})

    def post_check(self, request: Request) -> None:
        """Whoever answers for the connection decides whether its sign-in may change something, and not the flow."""
        if request.method == "POST" and not self.allow_post:
            message = (
                "This connection sends no POST, because one can change something in the service. "
                "Somebody who may change the connection can allow it there"
            )
            raise DefinitionError(message, field="request.method", code="post_refused")

    def question(self, request: Request, step: Params, url: httpx.URL | None = None) -> Question:
        """What to send for a page. `url` is the address of the page, if the service has named it."""
        self.post_check(request)
        inside = request.pages is not None and request.pages.in_body
        url = url or self.address(request, {} if inside else step)
        if request.method == "GET":
            return Question(url)
        content = request.content(step if inside else {})
        return Question(url, "POST", content, ENCODINGS[request.encoding], again=request.read_only)

    def web(self, attempts: int = ATTEMPTS) -> Web:
        tokens = self.tokens()
        transport = SignedTransport(httpx.URL(self.url), *self.signature(), tokens, self.known)
        client = httpx.Client(
            transport=transport, headers=self.headers, timeout=self.timeout, follow_redirects=True, max_redirects=10
        )
        return Web(client, transport, self.timeout, attempts, tokens)

    def excerpt(self, answer: Answer) -> str:
        return self.hidden(" ".join(answer.content[:4000].decode(errors="replace").split()))[:200]

    def accept(self, answer: Answer, request: Request | None = None) -> None:
        """A refusal as an error that says what to change, or as one that is worth another try."""
        if answer.dropped:
            message = f"The service leads to {answer.url}, where a POST does not go by itself. Ask that address instead"
            raise DefinitionError(self.hidden(message), field="request")
        if answer.ok:
            return
        text = self.hidden(f"{answer.url} answered {answer.status} {answer.reason}")
        text = f"{text}: {self.excerpt(answer)}".rstrip(": ")
        if answer.status in PASSING:
            if request and not request.repeatable:
                raise StepError(f"{text}. {ONCE}")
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
        if answer.status == 204:
            return None, pl.DataFrame()
        found = self.format(answer, place)
        if found.name == "ndjson" and not answer.content.strip():
            return None, pl.DataFrame()
        if found.name != "json":
            return None, found.read(answer.content, place.options).collect()
        try:
            body = json.loads(answer.content)
        except ValueError:
            text = self.hidden(f"{answer.url} did not answer with JSON but with {answer.kind or 'something else'}")
            raise DefinitionError(f"{text}: {self.excerpt(answer)}", field="request") from None
        list_found = tree_pick(body, request.rows)
        if complains(body) and (list_found is None or not (later or list_found)):
            text = self.hidden(f"{answer.url} answered with an error in the place of rows")
            raise DefinitionError(f"{text}: {self.excerpt(answer)}", field="request")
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
        question, web = self.question(request, asked), self.web(attempts)
        with web.client:
            while True:
                answer = web.ask(question)
                if ways and ways.counts and count > 1 and answer.status == 404:
                    return
                self.accept(answer, request)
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
                    question, asked = self.question(request, {}, web.transport.meant(answer.url).join(step)), {}
                else:
                    question, asked = self.question(request, step), step
                before, count = rows, count + 1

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
        if request is None or request.pages or request.method != "GET" or place.refresh != "always":
            return False
        return format_known(request.path.partition("?")[0] or httpx.URL(self.url).path) is not None

    def state(self, place: Place) -> str:
        url = self.address(self.request(place), {})
        if not self.tells(place):
            return ""
        with (web := self.web(1)).client:
            try:
                answer = web.ask(Question(url, "HEAD"))
            except ConnectionError:
                return ""
        return (answer.headers.get("etag") or answer.headers.get("last-modified", "")) if answer.ok else ""

    def browse(self, prefix: str = "") -> list[Entry]:
        """Nothing, because a service has no list of what it knows. An error when it does not let us in."""
        with (web := self.web(1)).client:
            answer = web.ask(Question(self.url))
        if answer.status == 401 or answer.status in PASSING:
            self.accept(answer)
        return []


def joined(pages: list[pl.DataFrame]) -> pl.LazyFrame:
    """One table. A column has the type that holds the values of all pages."""
    # An empty page says nothing about types.
    filled = [page for page in pages if page.height]
    if not filled:
        raise EmptyAnswer(next((page.schema for page in pages if page.width), pl.Schema()))
    return pl.concat(filled, how="diagonal_relaxed").lazy()
