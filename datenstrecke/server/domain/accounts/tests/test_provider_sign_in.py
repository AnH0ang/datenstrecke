"""Signing in through the routes of the providers. Only what a provider answers over HTTP is made up."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import principal_of
from datenstrecke.server.domain.accounts.controllers import providers as routes
from datenstrecke.server.domain.accounts.services.groups import GroupService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.tests.client import got

SERVERS = {"oidc": "https://login.test", "google": "https://accounts.google.com", "gitlab": "https://gitlab.com"}
PUBLIC = ["google", "gitlab", "github"]
ORIGIN = "http://testserver"


def pages_of(provider, email, verified, claims):
    if provider == "github":
        return {
            "https://github.com/login/oauth/access_token": {"access_token": "z"},
            "https://api.github.com/user": {"id": 1, "login": "pat", "name": "Pat Doe", "email": None},
            "https://api.github.com/user/emails": [{"email": email, "primary": True, "verified": bool(verified)}],
        }
    server = SERVERS[provider]
    return {
        f"{server}/.well-known/openid-configuration": {
            "authorization_endpoint": f"{server}/authorize",
            "token_endpoint": f"{server}/token",
            "userinfo_endpoint": f"{server}/userinfo",
        },
        f"{server}/token": {"access_token": "z"},
        f"{server}/userinfo": {
            "sub": "1",
            "name": "Pat Doe",
            "email": email,
            **({} if verified is None else {"email_verified": verified}),
            **claims,
        },
    }


@pytest.fixture
def come(browser, providers, settings, monkeypatch):
    """Go to a provider and come back as somebody. Answers with the browser and the address it ends at."""
    settings.server.admin_email = "boss@example.com"

    async def walk(
        provider="oidc", email="pat@example.com", verified=None, answer="code=c", without="", state=None, **claims
    ):
        pages = pages_of(provider, email, verified, claims)

        def respond(request):
            url = str(request.url)
            if url not in pages or (without and without in url):
                return httpx.Response(404, json={"error": "not_found"})
            return httpx.Response(200, json=pages[url])

        monkeypatch.setattr(routes, "http_open", lambda: httpx.AsyncClient(transport=httpx.MockTransport(respond)))
        client = browser()
        buttons = (await got(client, "/session"))["providers"]
        [url] = [button["url"] for button in buttons if button["id"] == provider]
        there = (await client.post(f"{ORIGIN}{url}?next=/inbox")).headers["Location"]
        query = parse_qs(urlsplit(there).query)
        assert query["redirect_uri"] == [f"{ORIGIN}{url}callback/"]
        assert query["code_challenge_method"] == ["S256"]
        end = await client.get(f"{ORIGIN}{url}callback/?{answer}&state={state or query['state'][0]}")
        return client, end.headers["Location"]

    return walk


async def people(session):
    return await session.scalar(select(func.count()).select_from(m.User))


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
async def test_a_verified_address_opens_the_account_that_was_added(come, shop, make, db_session, provider):
    users = UserService(db_session)
    added = await users.add_person(email="pat@example.com", password="of-somebody-else")
    await make.binding(added, shop)
    client, end = await come(provider, verified=True)
    assert end == "/inbox"
    assert [project["slug"] for project in (await got(client, "/projects"))["projects"]] == ["shop"]
    # Whoever signed up with the address before has no way in any more.
    await db_session.refresh(added, ["password"])
    assert added.password.startswith("!")


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
async def test_somebody_new_gets_an_account_without_access(come, provider):
    client, end = await come(provider, email="Pat@example.com", verified=True)
    assert end == "/inbox"
    session = await got(client, "/session")
    assert (session["user"]["email"], session["user"]["name"]) == ("pat@example.com", "Pat Doe")
    assert session["instance_scopes"] == []


async def test_the_same_address_is_the_same_person_at_every_provider(come, db_session):
    for provider in ("oidc", *PUBLIC, "oidc"):
        assert (await come(provider, verified=True))[1] == "/inbox"
    assert await people(db_session) == 1


async def test_who_is_not_let_in_ends_at_the_sign_in(come, db_session):
    await UserService(db_session).add_person(email="pat@example.com")
    await db_session.commit()
    assert (await come())[1] == "/sign-in?refused=true"
    assert (await come(answer="error=access_denied"))[1] == "/sign-in?refused=true"
    assert await people(db_session) == 1


async def test_nobody_ends_a_sign_in_that_another_browser_began(come, db_session):
    assert (await come(verified=True, state="forged"))[1] == "/sign-in?refused=true"
    assert await people(db_session) == 0


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
async def test_a_provider_that_fails_ends_at_the_sign_in(come, db_session, provider):
    assert (await come(provider, verified=True, without="token"))[1] == "/sign-in?refused=true"
    assert await people(db_session) == 0


@pytest.mark.parametrize("provider", PUBLIC)
async def test_a_public_provider_makes_no_account_for_an_address_that_it_did_not_check(come, db_session, provider):
    assert (await come(provider, verified=False))[1] == "/sign-in?refused=true"
    assert await people(db_session) == 0


@pytest.mark.parametrize(("verified", "admin"), [(None, False), (True, True)])
async def test_only_a_verified_address_makes_the_administrator(come, verified, admin):
    client, _ = await come(email="Boss@example.com", verified=verified)
    assert ("instance:admin" in (await got(client, "/session"))["instance_scopes"]) == admin


async def test_without_an_address_in_the_settings_nobody_becomes_the_administrator(come, settings):
    settings.server.admin_email = ""
    client, _ = await come(verified=True)
    assert (await got(client, "/session"))["instance_scopes"] == []


async def test_the_operator_can_vouch_for_the_provider_of_the_company_only(come, settings, db_session):
    settings.oidc.email_verified = True
    assert (await come("google", email="boss@example.com"))[1] == "/sign-in?refused=true"
    await come(email="boss@example.com")
    boss = await UserService(db_session).get_one(email="boss@example.com")
    assert (await principal_of(db_session, boss)).scopes("", "")


async def test_groups_come_from_the_provider_of_the_company_only(come, db_session):
    groups = GroupService(db_session)

    async def held():
        return await groups.names_of(await UserService(db_session).get_one(email="pat@example.com"))

    await come("gitlab", verified=True, groups=["ops"])
    assert await held() == []
    await come("oidc", verified=True, groups=["ml"])
    assert await held() == ["ml"]
    await come("gitlab", verified=True, groups=["ops"])
    assert await held() == ["ml"]
    # A provider that says nothing about groups changes none, and one that names no group takes them all.
    await come("oidc", verified=True)
    await come("oidc", verified=True, groups="ops")
    assert await held() == ["ml"]
    await come("oidc", verified=True, groups=[])
    assert await held() == []


async def test_a_provider_without_an_endpoint_for_claims_has_them_in_its_token(come, monkeypatch):
    from base64 import urlsafe_b64encode

    claims = b'{"sub": "1", "email": "pat@example.com", "name": "Pat Doe"}'
    token = f"head.{urlsafe_b64encode(claims).decode().rstrip('=')}.signature"
    original = pages_of

    def pages(*args):
        found = original(*args)
        del found["https://login.test/.well-known/openid-configuration"]["userinfo_endpoint"]
        found["https://login.test/token"]["id_token"] = token
        return found

    monkeypatch.setitem(globals(), "pages_of", pages)
    client, _ = await come()
    assert (await got(client, "/session"))["user"]["name"] == "Pat Doe"


async def test_who_comes_back_goes_only_to_the_studio(browser, providers, monkeypatch):
    monkeypatch.setattr(
        routes,
        "http_open",
        lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"authorization_endpoint": "https://login.test/authorize"})
            )
        ),
    )
    import msgspec

    from datenstrecke.server.domain.accounts.controllers.providers import Trip
    from datenstrecke.server.lib.crypt import cipher

    for onward in ("//evil.example", "https://evil.example", "/\\evil.example"):
        client = browser()
        await client.post(f"{ORIGIN}/accounts/oidc/oidc/login/", params={"next": onward})
        assert msgspec.json.decode(cipher().decrypt(client.cookies["sign_in"].strip(chr(34))), type=Trip).next == "/"


async def test_a_provider_without_keys_has_no_address(browser):
    client = browser()
    for url in ("/accounts/oidc/google/login/", "/accounts/github/login/"):
        assert (await client.post(f"{ORIGIN}{url}")).status_code == 404
    assert (await client.get(f"{ORIGIN}/accounts/github/login/callback/")).status_code == 404
    assert (await client.post(f"{ORIGIN}/accounts/email/")).status_code in (404, 405)
