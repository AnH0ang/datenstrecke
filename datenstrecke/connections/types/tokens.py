"""The sign-in with OAuth 2.0 and client credentials: one token for all questions, until it runs out."""

import json
import time
from base64 import b64encode
from dataclasses import dataclass, field
from functools import cache
from threading import Lock
from typing import Any, ClassVar
from urllib.parse import quote_plus

import httpx

from datenstrecke.connections.types.hiding import blanked
from datenstrecke.core.exceptions import DefinitionError

SPARE = 30
"""Seconds before its end at which a token is no longer used, because a question takes time as well."""

type Way = tuple[dict[str, str], dict[str, str]]
"""A form that asks for a token, and the headers that go with it."""


@dataclass
class TokenSource:
    """Asks for a token when one is needed. It is only kept here, in the memory of the process."""

    advice: ClassVar[str] = "Check the ID and the secret of the client, and the scope"
    address: str
    client: str
    secret: str = field(repr=False)
    scope: str = ""
    timeout: float = 60
    token: str = field(default="", repr=False)
    until: float = 0
    issued: list[str] = field(default_factory=list, repr=False)
    """Every token so far, to blank it out where a service repeats it."""
    lock: Lock = field(default_factory=Lock, repr=False)

    @property
    def pair(self) -> str:
        return b64encode(f"{quote_plus(self.client)}:{quote_plus(self.secret)}".encode()).decode()

    def current(self) -> str:
        with self.lock:
            if not self.token or time.monotonic() >= self.until:
                self.renew()
            return self.token

    def forget(self) -> None:
        self.token = ""

    def renew(self) -> None:
        answer = self.ask()
        try:
            body = json.loads(answer.content)
        except ValueError:
            body = None
        fields = body if isinstance(body, dict) else {}
        token, lasts = fields.get("access_token"), fields.get("expires_in")
        if not isinstance(token, str) or not token.strip():
            raise DefinitionError(self.refusal(answer, fields), field="connection")
        seconds = float(str(lasts)) if str(lasts).replace(".", "", 1).isdecimal() else float("inf")
        self.token, self.until = token.strip(), time.monotonic() + max(seconds - SPARE, seconds / 2)
        self.issued.append(self.token)

    def ways(self) -> list[Way]:
        """With the sign-in in the header, as the standard wants it, or else in the form, as some services do."""
        form = {"grant_type": "client_credentials", **({"scope": self.scope} if self.scope else {})}
        own = {"client_id": self.client, "client_secret": self.secret}
        return [(form, {"Authorization": f"Basic {self.pair}"}), ({**form, **own}, {})]

    def ask(self) -> httpx.Response:
        """The answer to the first way that is not refused, or else to the last one."""
        first, *others = self.ways()
        # Another address never gets the secret, so a redirect is not followed.
        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
            try:
                answer = client.post(self.address, data=first[0], headers=first[1])
                for form, headers in others:
                    if answer.status_code in (400, 401):
                        answer = client.post(self.address, data=form, headers=headers)
            except httpx.TransportError as error:
                raise ConnectionError(f"{self.address}: {error or type(error).__name__}") from None
        if answer.status_code == 429 or answer.status_code >= 500:
            raise ConnectionError(f"{self.address} answered {answer.status_code} {answer.reason_phrase}")
        return answer

    def refusal(self, answer: httpx.Response, body: dict[str, Any]) -> str:
        """Why there is no token. Of the answer, only the fields that hold an error are repeated."""
        told = f"{self.address} answered {answer.status_code} {answer.reason_phrase}"
        if answer.is_redirect:
            return f"{told}. Enter the address that it leads to as the address of the token"
        text = ": ".join([told, *(str(body[name]) for name in ("error", "error_description") if name in body)])
        text = blanked(text, [self.secret, self.pair, *self.issued])
        return f"{text[:300]}. It gave no token. {self.advice}"


@cache
def token_source(address: str, client: str, secret: str, scope: str, timeout: float) -> TokenSource:
    """One for each client, so that a build with many questions asks for one token."""
    return TokenSource(address, client, secret, scope, timeout)
