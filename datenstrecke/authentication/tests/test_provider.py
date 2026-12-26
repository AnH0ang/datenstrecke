"""Signing in through the routes of the provider. Only what the provider answers is made up."""

from urllib.parse import parse_qs, urlsplit

import pytest
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from allauth.socialaccount.providers.openid_connect.views import OpenIDConnectOAuth2Adapter
from django.test import Client

from datenstrecke.access.selectors import scopes_effective
from datenstrecke.authentication.services import token_create
from datenstrecke.runs.tests.factories import BindingFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse-battery"
SITE = "https://login.example.com"


@pytest.fixture(autouse=True)
def provider(roles, settings, monkeypatch):
    options = {"server_url": SITE, "email_authentication": True, "verified_email": False}
    app = {"provider_id": "oidc", "name": "Company login", "client_id": "x", "secret": "y", "settings": options}
    settings.SOCIALACCOUNT_PROVIDERS = {"openid_connect": {"OAUTH_PKCE_ENABLED": True, "APPS": [app]}}
    settings.DATENSTRECKE_ADMIN_EMAIL = "boss@example.com"
    places = {"authorization_endpoint": f"{SITE}/authorize", "token_endpoint": f"{SITE}/token"}
    monkeypatch.setattr(OpenIDConnectOAuth2Adapter, "openid_config", places)
    monkeypatch.setattr(OAuth2Client, "get_access_token", lambda *args, **options: {"access_token": "z"})
    return options


@pytest.fixture
def come(monkeypatch):
    """Go to the provider and come back as somebody. Answers with the browser and the address it ends at."""

    def walk(sub="1", *, query="", back="code=c", client=None, **claims):
        monkeypatch.setattr(OpenIDConnectOAuth2Adapter, "_fetch_user_info", lambda *args: {"sub": sub, **claims})
        client = client or Client()
        there = client.post(f"/accounts/oidc/oidc/login/?next=/inbox{query}")
        assert there.headers["Location"].startswith(f"{SITE}/authorize")
        state = parse_qs(urlsplit(there.headers["Location"]).query)["state"][0]
        return client, client.get(f"/accounts/oidc/oidc/login/callback/?{back}&state={state}").headers["Location"]

    return walk


def person(client):
    user = client.get("/api/v1/session").json()["user"]
    return user and user["email"]


def scopes(email):
    return scopes_effective(user=User.objects.get(email=email), project="", environment="")


def test_the_groups_of_the_provider_are_taken_over(come):
    come(email="pat@example.com", groups=["ml", "ops"])
    come(email="pat@example.com", groups=["ops"])
    assert list(User.objects.get().groups.values_list("name", flat=True)) == ["ops"]


def test_somebody_new_gets_an_account_without_a_role(come):
    client, end = come(email="New@example.com", name="New Person", groups=["ml"])
    assert (person(client), end) == ("new@example.com", "/inbox")
    assert scopes("new@example.com") == []
    again, _ = come(email="new@example.com")
    assert person(again) == "new@example.com"
    assert User.objects.count() == 1


def test_a_verified_address_opens_the_account_that_was_added(come, shop):
    added = user_create(email="pat@example.com")
    BindingFactory(user=added, role_name="viewer", project=shop)
    client, _ = come(email="pat@example.com", email_verified=True)
    assert [project["slug"] for project in client.get("/api/v1/projects").json()["projects"]] == ["shop"]
    assert User.objects.filter(email="pat@example.com").count() == 1
    again, _ = come(email="pat@example.com", email_verified=True)
    assert person(again) == "pat@example.com"


def test_the_owner_of_an_address_takes_the_account_over(come, shop):
    """Whoever signed up with the address before the provider was set up loses every way in."""
    early = Client()
    taken = user_create(email="pat@example.com", password=PASSWORD)
    BindingFactory(user=taken, role_name="viewer", project=shop)
    early.force_login(taken, backend="django.contrib.auth.backends.ModelBackend")
    token_create(owner=taken, project=shop, name="kept", scopes=["project:read"], days=5)
    client, _ = come(email="pat@example.com", email_verified=True)
    assert person(client) == "pat@example.com"
    assert person(early) is None
    taken.refresh_from_db()
    assert not taken.has_usable_password()
    assert not taken.tokens.exists()


def test_the_owner_of_an_address_removes_an_unverified_way_in(come):
    first, _ = come("squatter", email="pat@example.com")
    assert person(first) == "pat@example.com"
    come("owner", email="pat@example.com", email_verified=True)
    assert person(first) is None
    again, end = come("squatter", email="pat@example.com")
    assert (person(again), end) == (None, "/sign-in?problem=address_taken")


def test_an_unverified_address_opens_no_account(come):
    user_create(email="pat@example.com")
    client, end = come(email="pat@example.com", email_verified=False)
    assert (person(client), end) == (None, "/sign-in?problem=address_taken")
    assert User.objects.filter(email="pat@example.com").count() == 1


def test_the_operator_can_vouch_for_the_provider(come, provider):
    provider["verified_email"] = True
    user_create(email="pat@example.com")
    assert person(come(email="pat@example.com")[0]) == "pat@example.com"
    come("2", email="boss@example.com")
    assert "instance:admin" in scopes("boss@example.com")


def test_only_a_verified_address_makes_the_administrator(come):
    come(email="boss@example.com", email_verified=False)
    assert scopes("boss@example.com") == []
    come(email="Boss@example.com", email_verified=True)
    assert "instance:admin" in scopes("boss@example.com")


def test_a_password_never_makes_the_administrator(client):
    user_create(email="boss@example.com", password=PASSWORD)
    body = {"email": "boss@example.com", "password": PASSWORD}
    assert client.post("/api/v1/session/create", body, content_type="application/json").status_code == 200
    assert scopes("boss@example.com") == []


def test_every_refusal_ends_at_the_sign_in(come):
    assert come()[1] == "/sign-in?problem=no_address"
    assert come(back="error=access_denied")[1] == "/sign-in?problem=cancelled"
    assert come(back="error=server_error")[1] == "/sign-in?problem=failed"
    assert Client().get("/accounts/oidc/oidc/login/callback/?code=c&state=no").headers["Location"].endswith("=failed")
    come(email="gone@example.com")
    User.objects.filter(email="gone@example.com").update(is_active=False)
    assert come(email="gone@example.com")[1] == "/sign-in?problem=inactive"


def test_an_account_is_never_connected_by_hand(come):
    client, _ = come("1", email="pat@example.com")
    assert come("2", query="&process=connect", client=client, email="eve@example.com")[1] == "/sign-in?problem=failed"
    assert User.objects.get(email="pat@example.com").socialaccount_set.count() == 1


def test_the_page_before_the_provider_still_renders():
    assert Client().get("/accounts/oidc/oidc/login/").status_code == 200
