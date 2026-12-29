"""Asks a web service: signs in, waits when it is told to, and gives up when it takes too long."""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

PASSING = {429, 500, 502, 503, 504}
"""What a service answers when the same question can work a moment later."""
ATTEMPTS = 5
PATIENCE = 120
"""Seconds to wait before another attempt at most. A service that wants more is asked again by the next build."""


@dataclass(frozen=True)
class Answer:
    url: httpx.URL
    status: int
    reason: str
    headers: httpx.Headers
    links: dict[str | None, dict[str, str]]
    content: bytes
    seconds: float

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

    Only the service itself gets the sign-in, and not another host that it leads to.
    """

    def __init__(self, base: httpx.URL, headers: Mapping[str, str], params: Mapping[str, str]) -> None:
        super().__init__()
        self.base, self.headers, self.params = base, headers, params

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if (request.url.scheme, request.url.netloc) == (self.base.scheme, self.base.netloc):
            headers = request.headers.copy()
            headers.update(self.headers)
            url = request.url.copy_merge_params(self.params)
            request = httpx.Request(
                request.method, url, headers=headers, stream=request.stream, extensions=request.extensions
            )
        response = super().handle_request(request)
        if "location" in response.headers:
            # A service that leads on repeats the parameters.
            response.headers["location"] = str(self.clean(httpx.URL(response.headers["location"])))
        return response

    def clean(self, url: httpx.URL) -> httpx.URL:
        """An address from an answer, without the sign-in that the service has copied into it."""
        for name in self.params:
            url = url.copy_remove_param(name)
        return url


@dataclass(frozen=True)
class Web:
    client: httpx.Client
    timeout: float
    attempts: int = ATTEMPTS

    def ask(self, url: httpx.URL | str, method: str = "GET") -> Answer:
        """The answer, also when it is a refusal. No answer at all is an error that is worth another try."""
        for attempt in range(1, self.attempts + 1):
            wait = 2.0**attempt
            try:
                answer = self.ask_once(url, method)
                if answer.status not in PASSING or attempt == self.attempts:
                    return answer
                wait = retry_after(answer.headers.get("retry-after", "")) or wait
                if wait > PATIENCE:
                    return answer
            except httpx.LocalProtocolError:
                # Its message holds the header, which can be the sign-in.
                raise ConnectionError("The sign-in or a header holds a character that is not allowed") from None
            except httpx.TransportError as error:
                if attempt == self.attempts:
                    raise ConnectionError(f"{url}: {error or type(error).__name__}") from None
            time.sleep(wait)
        raise AssertionError("The last attempt returns or raises")

    def ask_once(self, url: httpx.URL | str, method: str) -> Answer:
        started, content = time.monotonic(), bytearray()
        with self.client.stream(method, url) as response:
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
            )


def retry_after(text: str) -> float | None:
    """The seconds that a service wants to be left alone, given as a number or as a point in time."""
    if text.strip().isdecimal():
        return float(text)
    try:
        return max((parsedate_to_datetime(text) - datetime.now(UTC)).total_seconds(), 0.1)
    except (TypeError, ValueError):
        return None
