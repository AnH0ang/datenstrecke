"""Asks a web service: signs in, waits when it is told to, and gives up when it takes too long."""

import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from datenstrecke.connections.types.hiding import IN_ADDRESS, blanked
from datenstrecke.connections.types.tokens import TokenSource
from datenstrecke.core.exceptions import StepError

PASSING = {429, 500, 502, 503, 504}
"""What a service answers when the same question can work a moment later."""
ATTEMPTS = 5
PATIENCE = 120
"""Seconds to wait before another attempt at most. A service that wants more is asked again by the next build."""
ONCE = "The request was sent only once, because a POST can change something. If it only reads, set read_only: true"


def address_check(url: str) -> str:
    """An address that somebody has typed. It is shown, so nothing in it may be a secret."""
    try:
        found = httpx.URL(url.strip())
    except httpx.InvalidURL as error:
        raise ValueError(f"This is no address: {error}") from error
    if found.scheme not in ("http", "https") or not found.host:
        raise ValueError("Give an address that starts with https:// or http://")
    if found.userinfo or found.query:
        raise ValueError("The address is shown to everybody. The user, the password or the key belong in the sign-in")
    return url.strip().rstrip("/")


@dataclass(frozen=True)
class Question:
    url: httpx.URL | str
    method: str = "GET"
    content: bytes = b""
    kind: str = ""
    """What the content is, for the header `Content-Type`."""
    again: bool = True
    """Whether the service may get it more than once."""
    once: str = ONCE
    """What an error says about a question that was sent only once."""
    headers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Answer:
    url: httpx.URL
    status: int
    reason: str
    headers: httpx.Headers
    links: dict[str | None, dict[str, str]]
    content: bytes
    seconds: float
    dropped: bool = False
    """Whether a redirect has turned a POST into a GET, so that this answers another question."""

    @property
    def ok(self) -> bool:
        return self.status < 400

    @property
    def kind(self) -> str:
        return self.headers.get("content-type", "").partition(";")[0].strip().lower()

    @property
    def next(self) -> str:
        """The address of the next page, as the header `Link` has it."""
        return self.links.get("next", {}).get("url", "")


class SignedTransport(httpx.HTTPTransport):
    """Signs in below everything that writes addresses down, so that no log and no error can hold a secret.

    Only the service itself gets the sign-in, and not another host that it leads to. `secrets` gives everything that is
    blanked out in an address, which a service can have put there itself.
    """

    def __init__(
        self,
        base: httpx.URL,
        headers: Mapping[str, str],
        params: Mapping[str, str],
        tokens: TokenSource | None = None,
        secrets: Callable[[], Iterable[str]] = tuple,
    ) -> None:
        super().__init__()
        self.base, self.headers, self.params, self.tokens, self.secrets = base, headers, params, tokens, secrets
        self.blanked: dict[httpx.URL, httpx.URL] = {}
        """Each address that was blanked out to the one that it stands for."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if (meant := self.meant(request.url)) != request.url:
            request = httpx.Request(
                request.method, meant, headers=request.headers, stream=request.stream, extensions=request.extensions
            )
        if (request.url.scheme, request.url.netloc) == (self.base.scheme, self.base.netloc):
            headers = request.headers.copy()
            headers.update(self.headers)
            if self.tokens:
                try:
                    headers["Authorization"] = f"Bearer {self.tokens.current()}"
                except ConnectionError as error:
                    # Nothing was asked yet, so another attempt does no harm.
                    raise httpx.ConnectError(str(error), request=request) from None
            url = request.url.copy_merge_params(self.params)
            request = httpx.Request(
                request.method, url, headers=headers, stream=request.stream, extensions=request.extensions
            )
        response = super().handle_request(request)
        if "location" in response.headers:
            response.headers["location"] = str(self.shown(request.url.join(response.headers["location"])))
        return response

    def shown(self, url: httpx.URL) -> httpx.URL:
        """An address as it may be written down. What the service has copied into it is added below again."""
        for name in self.params:
            url = url.copy_remove_param(name)
        found = url.copy_with(raw_path=blanked(url.raw_path.decode(), self.secrets(), IN_ADDRESS).encode())
        if found != url:
            self.blanked[found] = url
        return found

    def meant(self, url: httpx.URL) -> httpx.URL:
        """What an address stands for that was blanked out."""
        return self.blanked.get(url, url)


@dataclass(frozen=True)
class Web:
    client: httpx.Client
    transport: SignedTransport
    timeout: float
    attempts: int = ATTEMPTS
    tokens: TokenSource | None = field(default=None, repr=False)

    def ask(self, question: Question) -> Answer:
        """The answer, also when it is a refusal. No answer at all is an error that is worth another try."""
        question = replace(question, url=self.transport.shown(httpx.URL(question.url)))
        answer = self.ask_patiently(question)
        if answer.status == 401 and question.again and self.tokens:
            # A service can take a token back before its time.
            self.tokens.forget()
            return self.ask_patiently(question)
        return answer

    def ask_patiently(self, question: Question) -> Answer:
        for attempt in range(1, self.attempts + 1):
            wait = 2.0**attempt
            try:
                answer = self.ask_once(question)
                if answer.status not in PASSING or attempt == self.attempts or not question.again:
                    return answer
                wait = retry_after(answer.headers.get("retry-after", "")) or wait
                if wait > PATIENCE:
                    return answer
            except httpx.LocalProtocolError:
                # Its message holds the header, which can be the sign-in.
                raise ConnectionError("The sign-in or a header holds a character that is not allowed") from None
            except httpx.TransportError as error:
                text = f"{brief(question.url)}: {error or type(error).__name__}"
                if not question.again and not unsent(error, question):
                    raise StepError(f"{text}. {question.once}") from None
                if attempt == self.attempts:
                    raise ConnectionError(text) from None
            time.sleep(wait)
        raise AssertionError("The last attempt returns or raises")

    def ask_once(self, question: Question) -> Answer:
        started, content = time.monotonic(), bytearray()
        given: dict[str, Any] = {"content": question.content} if question.kind else {}
        headers = {**({"Content-Type": question.kind} if question.kind else {}), **question.headers}
        with self.client.stream(question.method, question.url, headers=headers, **given) as response:
            for part in response.iter_bytes():
                content += part
                if time.monotonic() - started > self.timeout:
                    raise httpx.ReadTimeout(f"The answer was not complete after {self.timeout:g} seconds")
            seconds = time.monotonic() - started
            return Answer(
                url=response.url,
                status=response.status_code,
                reason=response.reason_phrase,
                headers=response.headers,
                links=response.links,
                content=bytes(content),
                seconds=seconds,
                dropped=question.method == "POST" and any(step.status_code in (301, 302) for step in response.history),
            )


def unsent(error: httpx.TransportError, question: Question) -> bool:
    """Whether the service cannot have received a question. After a redirect it has."""
    if not isinstance(error, httpx.ConnectError | httpx.ConnectTimeout | httpx.PoolTimeout):
        return False
    return error.request.method == question.method and error.request.url == httpx.URL(question.url)


def brief(url: httpx.URL | str) -> str:
    """An address as an error names it. A long one would push the reason out of sight."""
    text = str(url)
    return text if len(text) <= 300 else f"{text[:300]}…"


def retry_after(text: str) -> float | None:
    """The seconds that a service wants to be left alone, given as a number or as a point in time."""
    if text.strip().isdecimal():
        return float(text)
    try:
        return max((parsedate_to_datetime(text) - datetime.now(UTC)).total_seconds(), 0.1)
    except (TypeError, ValueError):
        return None
