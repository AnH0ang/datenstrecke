"""The sign-in of a service account of Google."""

import json
import time
from dataclasses import dataclass
from functools import cache
from typing import ClassVar

from datenstrecke.connections.types.tokens import TokenSource, Way
from datenstrecke.core.exceptions import DefinitionError

TOKENS = "https://oauth2.googleapis.com/token"
GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
LASTS = 3600
"""Seconds that a letter is good for. Google takes none that wants more."""


@dataclass
class GoogleTokenSource(TokenSource):
    """Asks for a token with a letter that the private key has signed. The key itself is never sent."""

    advice: ClassVar[str] = "Check that the key of the service account still exists in Google Cloud"
    key_id: str = ""

    def ways(self) -> list[Way]:
        letter = self.letter()
        # Whoever reads it could ask for a token too.
        self.issued.append(letter)
        return [({"grant_type": GRANT, "assertion": letter}, {})]

    def letter(self) -> str:
        """Who asks, and what for."""
        try:
            from google.auth import crypt, jwt
        except ModuleNotFoundError as error:
            message = "A google_sheets connection needs google-auth. Add it to the dependencies of the project"
            raise DefinitionError(message, field="connection") from error
        now = int(time.time())
        claims = {"iss": self.client, "scope": self.scope, "aud": self.address, "iat": now, "exp": now + LASTS}
        try:
            signer = crypt.RSASigner.from_string(self.secret, self.key_id or None)
        except ValueError:
            raise unknown_key() from None
        return jwt.encode(signer, claims).decode()


@dataclass(frozen=True)
class ServiceAccount:
    """What the JSON key says about who signs in."""

    email: str
    key: str
    key_id: str

    @classmethod
    def read(cls, text: str) -> "ServiceAccount":
        try:
            found = json.loads(text)
        except ValueError:
            found = None
        fields = found if isinstance(found, dict) else {}
        if not all(isinstance(fields.get(name), str) for name in ("client_email", "private_key")):
            raise unknown_key()
        return cls(fields["client_email"], fields["private_key"], str(fields.get("private_key_id", "")))

    def tokens(self, scope: str, timeout: float) -> GoogleTokenSource:
        return google_token_source(TOKENS, self, scope, timeout)


def unknown_key() -> DefinitionError:
    message = "This is no key of a service account. Enter all of the JSON file that Google Cloud has made for it"
    return DefinitionError(message, field="connection")


@cache
def google_token_source(address: str, account: ServiceAccount, scope: str, timeout: float) -> GoogleTokenSource:
    """One for each account and scope, so that a build with many questions asks for one token."""
    return GoogleTokenSource(address, account.email, account.key, scope, timeout, key_id=account.key_id)
