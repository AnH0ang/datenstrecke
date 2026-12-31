"""The services of a vendor, such as HubSpot. Their address is known, and they answer with JSON."""

import json
from abc import ABC
from collections.abc import Iterable, Mapping
from typing import Any, ClassVar, Self

import httpx

from datenstrecke.connections.types.base import BaseConnection
from datenstrecke.connections.types.hiding import blanked
from datenstrecke.connections.types.place import Place
from datenstrecke.connections.types.tokens import TokenSource
from datenstrecke.connections.types.tree import tree_pick
from datenstrecke.connections.types.web import ATTEMPTS, PASSING, Answer, Question, SignedTransport, Web
from datenstrecke.core.exceptions import DefinitionError, StepError

ONCE = "The request was sent only once, because a second one could write the rows twice. Look whether they are there"


class ServiceRefusal(DefinitionError):
    """What a service does not do. Whoever has asked knows best what the status means there."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message, field="connection")
        self.status = status


class JsonService:
    """Asks one service, and gives its answers back as Python values. No error of it holds a secret."""

    def __init__(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        tokens: TokenSource | None = None,
        secrets: Iterable[str] = (),
        timeout: float = 60,
        attempts: int = ATTEMPTS,
        transport: type[SignedTransport] = SignedTransport,
    ) -> None:
        self.url, self.tokens, self.given = url, tokens, list(secrets)
        signed = transport(httpx.URL(url), headers or {}, {}, tokens, self.secrets)
        self.web = Web(httpx.Client(transport=signed, timeout=timeout), signed, timeout, attempts, tokens)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.web.client.close()

    def secrets(self) -> list[str]:
        """Everything that nobody may read."""
        tokens = self.tokens
        return [*self.given, *([tokens.secret, tokens.pair, *tokens.issued] if tokens else [])]

    def ask(self, path: str, params: Mapping[str, Any] | None = None, **options: Any) -> Any:
        """The JSON of an answer. The path can also be a whole address, as the one of a next page."""
        answer = self.answered(path, params, **options)
        try:
            return json.loads(answer.content) if answer.content else {}
        except ValueError:
            raise StepError(f"{self.named(answer)} and not with JSON") from None

    def answered(
        self,
        path: str,
        params: Mapping[str, Any] | None = None,
        *,
        method: str = "GET",
        body: Any = None,
        headers: Mapping[str, str] | None = None,
        again: bool = True,
    ) -> Answer:
        """The answer to a question, if it is none that refuses. A body is sent as JSON, and bytes as they are."""
        url = httpx.URL(path if path.startswith(("https://", "http://")) else f"{self.url}/{path}")
        content = body if isinstance(body, bytes) else b"" if body is None else json.dumps(body).encode()
        kind = "" if body is None else "application/octet-stream" if isinstance(body, bytes) else "application/json"
        question = Question(
            url.copy_merge_params(params) if params else url, method, content, kind, again, ONCE, headers or {}
        )
        answer = self.web.ask(question)
        self.accept(answer, again)
        return answer

    def named(self, answer: Answer) -> str:
        """Who has answered, without the parameters, which can be long."""
        text = f"{answer.url.copy_with(query=None)} answered {answer.status} {answer.reason}"
        return blanked(text, self.secrets()).strip()

    def accept(self, answer: Answer, again: bool = True) -> None:
        """A refusal as an error, or as one that is worth another try."""
        if answer.ok:
            return
        text = f"{self.named(answer)}: {self.said(answer)}".rstrip(": ")
        if answer.status == 429 or (answer.status in PASSING and again):
            raise ConnectionError(text)
        if answer.status in PASSING:
            raise StepError(f"{text}. {ONCE}")
        raise ServiceRefusal(text, answer.status)

    def said(self, answer: Answer) -> str:
        """The reason that the service gives, or else the start of its answer."""
        try:
            body = json.loads(answer.content)
        except ValueError:
            body = None
        found = tree_pick(body, "error.message") or tree_pick(body, "message")
        text = found if isinstance(found, str) else answer.content.decode(errors="replace")
        # A key has several lines, so it is only found before the text becomes one.
        return " ".join(blanked(text, self.secrets()).split())[:400].rstrip(".")


class BaseServiceConnection(BaseConnection, ABC):
    """Tables that a service hands out by their names. It knows no queries, and does not tell what has changed."""

    tables_are: ClassVar[str]
    """What a dataset names as its table."""

    def table(self, place: Place) -> str:
        if not place.table:
            message = f"A {self.type} connection takes a table, which is {self.tables_are}"
            raise DefinitionError(message, field="query" if place.query is not None else "table")
        if place.options:
            raise DefinitionError(f"A {self.type} connection takes no options", field="options")
        return place.table

    def tells(self, place: Place) -> bool:
        return False

    def state(self, place: Place) -> str:
        """Unknown without reading all of it."""
        return ""
