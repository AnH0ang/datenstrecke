from datetime import datetime
from typing import Annotated
from uuid import UUID

from msgspec import Meta

from datenstrecke.server.lib.schema import Email, Input, Output, Text

TokenName = Annotated[str, Meta(min_length=1, max_length=64, pattern=r"\S")]
Days = Annotated[int, Meta(ge=1, le=365)]
SomeScopes = Annotated[list[Text], Meta(min_length=1)]


class SignedInUser(Output):
    """The person who is signed in."""

    id: UUID
    email: str
    name: str
    groups: list[str]


class Provider(Output):
    """A way to sign in without a password."""

    id: str
    name: str
    url: Annotated[str, Meta(description="Where a form of the sign-in page posts to")]


class SessionInfo(Output):
    user: SignedInUser | None
    instance_scopes: list[str]
    password_sign_in: bool
    sign_up: bool
    providers: list[Provider]


class SignedIn(Output):
    user: SignedInUser


class SignedOut(Output):
    signed_out: bool = True


class Credentials(Input):
    email: Email
    password: Text


class AccountInput(Input):
    name: Annotated[str, Meta(min_length=1, max_length=150, pattern=r"\S")]
    email: Email
    password: Annotated[str, Meta(min_length=1, max_length=128)]


class Token(Output):
    """A token, without its secret."""

    id: UUID
    name: str
    prefix: str
    owner: str
    owner_id: UUID
    project: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    expired: bool


class TokenList(Output):
    tokens: list[Token]


class TokenCreated(Output):
    token: Token
    secret: Annotated[str, Meta(description="Shown once")]


class TokenInput(Input):
    name: TokenName
    scopes: SomeScopes
    project: Text
    days: Days = 90


class ServiceTokenInput(Input):
    name: TokenName
    scopes: SomeScopes
    days: Days = 90


class Revoked(Output):
    revoked: bool = True


class ServiceAccount(Output):
    """An account for a machine that works in a project."""

    id: UUID
    name: str
    built_in: bool
    created_at: datetime


class ServiceAccountList(Output):
    accounts: list[ServiceAccount]
    tokens: list[Token]


class ServiceAccountInput(Input):
    name: TokenName


class ServiceAccountCreated(Output):
    id: UUID
    name: str
