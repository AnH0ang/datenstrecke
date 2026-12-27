"""Signing in through the routes of the provider. Only what the provider answers is made up."""

from urllib.parse import parse_qs, urlsplit

import pytest
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from allauth.socialaccount.providers.openid_connect.views import OpenIDConnectOAuth2Adapter
from django.test import Client
from django.urls import reverse

from datenstrecke.access.selectors import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db


@pytest.fixture
def come(roles, settings, monkeypatch):
    """Go to the provider and come back as somebody. Answers with the browser and the address it ends at."""
    app = {"provider_id": "oidc", "name": "Login", "client_id": "x", "secret": "y", "settings": {"server_url": "x"}}
    settings.SOCIALACCOUNT_PROVIDERS = {"openid_connect": {"APPS": [app]}}
    settings.DATENSTRECKE_ADMIN_EMAIL = "boss@example.com"
    places = {"authorization_endpoint": "https://x.test/authorize", "token_endpoint": "https://x.test/token"}
    monkeypatch.setattr(OpenIDConnectOAuth2Adapter, "openid_config", places)
    monkeypatch.setattr(OAuth2Client, "get_access_token", lambda *args, **options: {"access_token": "z"})

    def walk(answer="code=c", **claims):
        monkeypatch.setattr(OpenIDConnectOAuth2Adapter, "_fetch_user_info", lambda *args: {"sub": "1", **claims})
        client = Client()
        there = client.post("/accounts/oidc/oidc/login/?next=/inbox").headers["Location"]
        state = parse_qs(urlsplit(there).query)["state"][0]
        end = client.get(f"/accounts/oidc/oidc/login/callback/?{answer}&state={state}", follow=True)
        return client, end.redirect_chain[-1][0]

    return walk


def test_a_verified_address_opens_the_account_that_was_added(come, shop):
    added = user_create(email="pat@example.com", password="of-somebody-else")
    BindingFactory(user=added, role_name="viewer", project=shop)
    client, end = come(email="pat@example.com", email_verified=True)
    assert end == "/inbox"
    assert [project["slug"] for project in client.get(reverse("api:projects:project-list")).json()["projects"]] == [
        "shop"
    ]
    added.refresh_from_db()
    assert not added.has_usable_password()


def test_who_is_not_let_in_ends_at_the_sign_in(come):
    user_create(email="pat@example.com")
    assert come(email="pat@example.com")[1] == "/sign-in?refused=true"
    assert come("error=access_denied")[1] == "/sign-in?refused=true"
    assert User.objects.filter(email="pat@example.com").count() == 1


@pytest.mark.parametrize(("claims", "admin"), [({}, False), ({"email_verified": True}, True)])
def test_only_a_verified_address_makes_the_administrator(come, claims, admin):
    come(email="Boss@example.com", **claims)
    boss = User.objects.get(email="boss@example.com")
    assert ("instance:admin" in scopes_effective(user=boss, project="", environment="")) == admin


def test_the_operator_can_vouch_for_the_provider(come, settings):
    settings.OIDC_EMAIL_VERIFIED = True
    come(email="boss@example.com")
    assert scopes_effective(user=User.objects.get(), project="", environment="")
