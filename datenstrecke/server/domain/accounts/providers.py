"""The places where somebody can sign in without a password. Each one is on as soon as the operator gave it keys."""

import json
from abc import ABC, abstractmethod
from base64 import urlsafe_b64decode
from dataclasses import dataclass, field
from typing import Any

import httpx

from datenstrecke.server.settings import ProviderSettings, settings_get


@dataclass(frozen=True)
class Person:
    """Who a provider says that somebody is."""

    uid: str
    name: str
    addresses: dict[str, bool]
    """E-mail addresses in lower case, the main one first, and whether the provider has checked them."""
    claims: dict[str, Any] = field(default_factory=dict)

    @property
    def email(self) -> str:
        return next(iter(self.addresses), "")

    @property
    def verified(self) -> list[str]:
        return [address for address, checked in self.addresses.items() if checked]


@dataclass(frozen=True)
class BaseProvider(ABC):
    id: str
    name: str
    keys: ProviderSettings
    company: bool = False
    """The provider of the company. Its people are let in with any address, and its groups count."""

    @property
    @abstractmethod
    def url(self) -> str:
        """Where the button of the sign-in page posts to. The provider sends people back below it."""

    @property
    @abstractmethod
    def scope(self) -> str:
        """What the provider is asked to tell."""

    @abstractmethod
    async def authorize_url(self, http: httpx.AsyncClient) -> str: ...

    @abstractmethod
    async def token(self, http: httpx.AsyncClient, form: dict[str, str]) -> dict[str, Any]: ...

    @abstractmethod
    async def person(self, http: httpx.AsyncClient, token: dict[str, Any]) -> Person: ...


async def json_of(response: httpx.Response) -> Any:
    response.raise_for_status()
    return response.json()


@dataclass(frozen=True)
class OidcProvider(BaseProvider):
    """Everything that speaks OpenID Connect. Its addresses come from the server itself."""

    server_url: str = ""
    vouched: bool = False
    """The operator says that every address of it is right."""

    @property
    def url(self) -> str:
        return f"/accounts/oidc/{self.id}/login/"

    @property
    def scope(self) -> str:
        return "openid profile email"

    async def configuration(self, http: httpx.AsyncClient) -> dict[str, Any]:
        address = self.server_url
        if "/.well-known/" not in address:
            address = f"{address.rstrip('/')}/.well-known/openid-configuration"
        return await json_of(await http.get(address))

    async def authorize_url(self, http: httpx.AsyncClient) -> str:
        return (await self.configuration(http))["authorization_endpoint"]

    async def token(self, http: httpx.AsyncClient, form: dict[str, str]) -> dict[str, Any]:
        found = await self.configuration(http)
        keys = (self.keys.client_id, self.keys.client_secret)
        if "client_secret_basic" in found.get("token_endpoint_auth_methods_supported", []):
            return await json_of(await http.post(found["token_endpoint"], data=form, auth=keys))
        return await json_of(await http.post(found["token_endpoint"], data={**form, "client_secret": keys[1]}))

    async def person(self, http: httpx.AsyncClient, token: dict[str, Any]) -> Person:
        endpoint = (await self.configuration(http)).get("userinfo_endpoint")
        if endpoint:
            bearer = {"Authorization": f"Bearer {token['access_token']}"}
            claims = await json_of(await http.get(endpoint, headers=bearer))
        else:
            # The token came straight from the provider over TLS, so its signature says nothing new.
            payload = token["id_token"].split(".")[1]
            claims = json.loads(urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        email = str(claims.get("email") or "").lower()
        checked = self.vouched or str(claims.get("email_verified")).lower() == "true"
        name = claims.get("name") or f"{claims.get('given_name', '')} {claims.get('family_name', '')}".strip()
        return Person(str(claims["sub"]), name, {email: checked} if email else {}, claims)


@dataclass(frozen=True)
class GithubProvider(BaseProvider):
    """GitHub does not speak OpenID Connect."""

    @property
    def url(self) -> str:
        return "/accounts/github/login/"

    @property
    def scope(self) -> str:
        return "user:email"

    async def authorize_url(self, http: httpx.AsyncClient) -> str:
        return "https://github.com/login/oauth/authorize"

    async def token(self, http: httpx.AsyncClient, form: dict[str, str]) -> dict[str, Any]:
        # GitHub answers with a form unless it is asked for JSON.
        return await json_of(
            await http.post(
                "https://github.com/login/oauth/access_token",
                data={**form, "client_secret": self.keys.client_secret},
                headers={"Accept": "application/json"},
            )
        )

    async def person(self, http: httpx.AsyncClient, token: dict[str, Any]) -> Person:
        bearer = {"Authorization": f"Bearer {token['access_token']}"}
        profile = await json_of(await http.get("https://api.github.com/user", headers=bearer))
        emails = await json_of(await http.get("https://api.github.com/user/emails", headers=bearer))
        ordered = sorted(emails, key=lambda item: not item["primary"])
        addresses = {item["email"].lower(): bool(item["verified"]) for item in ordered}
        return Person(str(profile["id"]), profile.get("name") or profile["login"], addresses, profile)


def provider_list() -> list[BaseProvider]:
    """The providers that the operator configured, the one of the company first."""
    settings = settings_get()
    oidc, google, gitlab, github = settings.oidc, settings.google, settings.gitlab, settings.github
    found: list[BaseProvider] = []
    if oidc.server_url:
        found.append(OidcProvider("oidc", oidc.name, oidc, True, oidc.server_url, oidc.email_verified))
    if google.client_id:
        found.append(OidcProvider("google", "Google", google, server_url="https://accounts.google.com"))
    if gitlab.client_id:
        found.append(OidcProvider("gitlab", "GitLab", gitlab, server_url="https://gitlab.com"))
    if github.client_id:
        found.append(GithubProvider("github", "GitHub", github))
    return found


def sign_up_open() -> bool:
    """A provider makes the accounts itself. Next to it, a form would let anybody take a colleague's address."""
    return settings_get().server.password_sign_in and not provider_list()
