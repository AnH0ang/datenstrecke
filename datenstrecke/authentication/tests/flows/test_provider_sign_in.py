"""Signing in through the routes of the providers. Only what a provider answers over HTTP is made up."""

import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.test import Client
from django.urls import reverse
from requests.adapters import BaseAdapter

from datenstrecke.access.selectors import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

SERVERS = {"oidc": "https://login.test", "google": "https://accounts.google.com", "gitlab": "https://gitlab.com"}
PUBLIC = ["google", "gitlab", "github"]


class Web(BaseAdapter):
    """What there is at each address. Everything else is not found."""

    def __init__(self, pages):
        super().__init__()
        self.pages = pages

    def send(self, request, **options):
        response = requests.Response()
        response.status_code = 200 if request.url in self.pages else 404
        response.headers["content-type"] = "application/json"
        response.raw = io.BytesIO(json.dumps(self.pages.get(request.url, {"error": "not_found"})).encode())
        response.url, response.request = request.url, request
        return response

    def close(self):
        pass


def pages_of(provider, email, verified, claims):
    if provider == "github":
        return {
            "https://github.com/login/oauth/access_token": {"access_token": "z"},
            "https://api.github.com/user": {"id": 1, "login": "pat", "name": "Pat Doe", "email": None},
            "https://api.github.com/user/emails": [{"email": email, "primary": True, "verified": verified}],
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
def come(roles, providers, settings, monkeypatch):
    """Go to a provider and come back as somebody. Answers with the browser and the address it ends at."""
    settings.DATENSTRECKE_ADMIN_EMAIL = "boss@example.com"

    def walk(provider="oidc", email="pat@example.com", verified=None, answer="code=c", without="", **claims):
        pages = pages_of(provider, email, verified, claims)
        session = requests.Session()
        session.mount("https://", Web({url: page for url, page in pages.items() if not without or without not in url}))
        monkeypatch.setattr(DefaultSocialAccountAdapter, "get_requests_session", lambda self: session)
        client = Client()
        buttons = client.get(reverse("api:authentication:session-get")).json()["providers"]
        [url] = [button["url"] for button in buttons if button["id"] == provider]
        there = client.post(f"{url}?next=/inbox").headers["Location"]
        state = parse_qs(urlsplit(there).query)["state"][0]
        end = client.get(f"{url}callback/?{answer}&state={state}", follow=True)
        return client, end.redirect_chain[-1][0]

    return walk


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_a_verified_address_opens_the_account_that_was_added(come, shop, provider):
    added = user_create(email="pat@example.com", password="of-somebody-else")
    BindingFactory(user=added, role_name="viewer", project=shop)
    client, end = come(provider, verified=True)
    assert end == "/inbox"
    assert [project["slug"] for project in client.get(reverse("api:projects:project-list")).json()["projects"]] == [
        "shop"
    ]
    added.refresh_from_db()
    assert not added.has_usable_password()


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_somebody_new_gets_an_account_without_access(come, provider):
    client, end = come(provider, email="Pat@example.com", verified=True)
    assert end == "/inbox"
    session = client.get(reverse("api:authentication:session-get")).json()
    assert (session["user"]["email"], session["user"]["name"]) == ("pat@example.com", "Pat Doe")
    assert session["instance_scopes"] == []


def test_the_same_address_is_the_same_person_at_every_provider(come):
    for provider in ("oidc", *PUBLIC):
        assert come(provider, verified=True)[1] == "/inbox"
    assert User.objects.count() == 1


def test_who_is_not_let_in_ends_at_the_sign_in(come):
    user_create(email="pat@example.com")
    assert come()[1] == "/sign-in?refused=true"
    assert come(answer="error=access_denied")[1] == "/sign-in?refused=true"
    assert User.objects.filter(email="pat@example.com").count() == 1


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_a_provider_that_fails_ends_at_the_sign_in(come, provider):
    assert come(provider, verified=True, without="token")[1] == "/sign-in?refused=true"
    assert not User.objects.exists()


@pytest.mark.parametrize("provider", PUBLIC)
def test_a_public_provider_makes_no_account_for_an_address_that_it_did_not_check(come, provider):
    assert come(provider, verified=False)[1] == "/sign-in?refused=true"
    assert not User.objects.exists()


@pytest.mark.parametrize(("verified", "admin"), [(None, False), (True, True)])
def test_only_a_verified_address_makes_the_administrator(come, verified, admin):
    come(email="Boss@example.com", verified=verified)
    boss = User.objects.get(email="boss@example.com")
    assert ("instance:admin" in scopes_effective(user=boss, project="", environment="")) == admin


def test_the_operator_can_vouch_for_the_provider_of_the_company_only(come, settings):
    company = settings.SOCIALACCOUNT_PROVIDERS["openid_connect"]["APPS"][0]
    company["settings"]["verified_email"] = True
    assert come("google", email="boss@example.com")[1] == "/sign-in?refused=true"
    come(email="boss@example.com")
    assert scopes_effective(user=User.objects.get(), project="", environment="")


def test_groups_come_from_the_provider_of_the_company_only(come):
    come("gitlab", verified=True, groups=["ops"])
    assert User.objects.get().group_names == []
    come("oidc", verified=True, groups=["ml"])
    assert User.objects.get().group_names == ["ml"]
    come("gitlab", verified=True, groups=["ops"])
    assert User.objects.get().group_names == ["ml"]


def test_a_provider_without_keys_has_no_address(settings):
    settings.SOCIALACCOUNT_PROVIDERS = {"openid_connect": {"APPS": []}, "github": {"APPS": []}}
    for url in ("/accounts/oidc/google/login/", "/accounts/github/login/", "/accounts/github/login/callback/"):
        assert Client().post(url).status_code == 404
