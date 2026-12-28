"""The way to a provider and back. The addresses are those that operators have registered there."""

import hashlib
import secrets
from base64 import urlsafe_b64encode
from urllib.parse import urlencode

import httpx
import msgspec
import structlog
from cryptography.fernet import InvalidToken
from litestar import Controller, Request, get, post
from litestar.datastructures import Cookie
from litestar.exceptions import NotFoundException
from litestar.response import Redirect

from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.accounts.authentication import session_cookie
from datenstrecke.server.domain.accounts.providers import BaseProvider, provider_list
from datenstrecke.server.domain.accounts.services.identities import IdentityService
from datenstrecke.server.domain.accounts.services.sessions import BrowserSessionService
from datenstrecke.server.lib.crypt import cipher
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.settings import settings_get

logger = structlog.get_logger(__name__)

COOKIE = "sign_in"
PATIENCE = 600
"""Seconds that somebody can take at the provider."""


class Trip(msgspec.Struct):
    """What a browser keeps while somebody is at a provider. Nobody can read or change it."""

    provider: str
    state: str
    """Comes back in the address, so that nobody can end a sign-in that this browser did not begin."""
    verifier: str
    """Proves to the provider that the one who ends the sign-in is the one who began it."""
    next: str


def http_open() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=10, follow_redirects=True)


def provider_get(name: str) -> BaseProvider:
    """A provider that is not configured has no address, instead of one that fails."""
    found = next((provider for provider in provider_list() if provider.id == name), None)
    if found is None:
        raise NotFoundException
    return found


def trip_cookie(value: str) -> Cookie:
    return Cookie(
        key=COOKIE,
        value=value,
        path="/accounts",
        max_age=PATIENCE if value else 0,
        httponly=True,
        secure=settings_get().server.secure_cookies,
        samesite="lax",
    )


def callback_url(request: Request, provider: BaseProvider) -> str:
    return f"{request.base_url}".rstrip("/") + f"{provider.url}callback/"


def refused() -> Redirect:
    return Redirect("/sign-in?refused=true", cookies=[trip_cookie("")])


async def leave(request: Request, provider: BaseProvider) -> Redirect:
    """Send somebody to a provider."""
    onward = request.query_params.get("next", "/")
    trip = Trip(
        provider=provider.id,
        state=secrets.token_urlsafe(24),
        verifier=secrets.token_urlsafe(48),
        # Only to a page of the Studio, and never to `//elsewhere.example`.
        next=onward if onward.startswith("/") and onward[1:2] not in ("/", "\\") else "/",
    )
    challenge = urlsafe_b64encode(hashlib.sha256(trip.verifier.encode()).digest()).rstrip(b"=").decode()
    query = {
        "client_id": provider.keys.client_id,
        "redirect_uri": callback_url(request, provider),
        "response_type": "code",
        "scope": provider.scope,
        "state": trip.state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    try:
        async with http_open() as http:
            there = await provider.authorize_url(http)
    except (httpx.HTTPError, KeyError, ValueError) as error:
        logger.warning("sign-in failed", provider=provider.id, reason=str(error))
        return refused()
    kept = cipher().encrypt(msgspec.json.encode(trip)).decode()
    joined = "&" if "?" in there else "?"
    return Redirect(f"{there}{joined}{urlencode(query)}", cookies=[trip_cookie(kept)])


async def arrive(request: Request, provider: BaseProvider, session: Session) -> Redirect:
    """Somebody comes back from a provider."""
    try:
        trip = msgspec.json.decode(cipher().decrypt(request.cookies.get(COOKIE, "").encode(), ttl=PATIENCE), type=Trip)
        given = request.query_params
        if trip.provider != provider.id or not secrets.compare_digest(trip.state, given.get("state", "")):
            raise ApplicationError("The sign-in was not begun in this browser")
        if "code" not in given:
            raise ApplicationError(given.get("error", "The provider sent no code"))
        async with http_open() as http:
            form = {
                "grant_type": "authorization_code",
                "code": given["code"],
                "redirect_uri": callback_url(request, provider),
                "client_id": provider.keys.client_id,
                "code_verifier": trip.verifier,
            }
            person = await provider.person(http, await provider.token(http, form))
        user = await IdentityService(session).sign_in(provider, person)
        key = await BrowserSessionService(session).start(user)
        await session.commit()
    except (ApplicationError, InvalidToken, httpx.HTTPError, KeyError, ValueError) as error:
        logger.warning("sign-in failed", provider=provider.id, reason=str(error) or type(error).__name__)
        return refused()
    return Redirect(trip.next, cookies=[session_cookie(key), trip_cookie("")])


class ProviderController(Controller):
    path = "/accounts"
    include_in_schema = False

    @post("/oidc/{provider:str}/login")
    async def oidc_leave(self, request: Request, provider: str) -> Redirect:
        return await leave(request, provider_get(provider))

    @get("/oidc/{provider:str}/login/callback", writes=True)
    async def oidc_arrive(self, request: Request, provider: str, db_session: Session) -> Redirect:
        return await arrive(request, provider_get(provider), db_session)

    @post("/github/login")
    async def github_leave(self, request: Request) -> Redirect:
        return await leave(request, provider_get("github"))

    @get("/github/login/callback", writes=True)
    async def github_arrive(self, request: Request, db_session: Session) -> Redirect:
        return await arrive(request, provider_get("github"), db_session)
