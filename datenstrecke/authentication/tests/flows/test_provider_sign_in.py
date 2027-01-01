"""Signing in through the routes of the providers. Only what a provider answers over HTTP is made up."""

import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialAccount
from django.core import signing
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from requests.adapters import BaseAdapter
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.selectors.places import scopes_outside
from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.access.services.administrators import instance_admin_setup
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.authentication.services.sign_ups import SALT, account_create
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

SERVERS = {"oidc": "https://login.test", "google": "https://accounts.google.com", "gitlab": "https://gitlab.com"}
PUBLIC = ["google", "gitlab", "github"]
NONE = {"openid_connect": {"APPS": []}, "github": {"APPS": []}}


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
            "https://api.github.com/user": {
                "id": claims.get("id", 1),
                "login": "pat",
                "name": "Pat Doe",
                "email": None,
            },
            "https://api.github.com/user/emails": [
                {"email": email, "primary": True, "verified": verified},
                *claims.get("emails", []),
            ],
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

    def walk(
        provider="oidc",
        email="pat@example.com",
        verified=None,
        answer="code=c",
        without="",
        client=None,
        process="",
        **claims,
    ):
        pages = pages_of(provider, email, verified, claims)
        session = requests.Session()
        session.mount("https://", Web({url: page for url, page in pages.items() if not without or without not in url}))
        monkeypatch.setattr(DefaultSocialAccountAdapter, "get_requests_session", lambda self: session)
        client = client or Client()
        buttons = client.get(reverse("api:authentication:session-get")).json()["providers"]
        [url] = [button["url"] for button in buttons if button["id"] == provider]
        there = client.post(f"{url}?next=/inbox{process}").headers["Location"]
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


def test_a_provider_asks_for_no_second_factor_of_ours(come):
    person = user_create(email="pat@example.com", password="correct-horse")
    SecondFactor.objects.create(user=person, key="A", confirmed_at=timezone.now())
    client, end = come(verified=True)
    assert end == "/inbox"
    assert client.get(reverse("api:authentication:session-get")).json()["user"]["email"] == "pat@example.com"


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_somebody_new_gets_an_account_that_reaches_nothing_of_others(come, provider):
    client, end = come(provider, email="Pat@example.com", verified=True)
    assert end == "/inbox"
    session = client.get(reverse("api:authentication:session-get")).json()
    assert (session["user"]["email"], session["user"]["name"]) == ("pat@example.com", "Pat Doe")
    assert session["instance_scopes"] == ["project:create"]
    assert client.get(reverse("api:projects:project-list")).json()["projects"] == []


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


@pytest.mark.parametrize("verified", [False, "false"])
def test_no_provider_makes_an_account_for_an_address_that_it_says_it_did_not_check(come, verified):
    """Members are added by their address, so whoever took it first would get what is meant for its owner."""
    assert come("oidc", verified=verified)[1] == "/sign-in?refused=true"
    assert not User.objects.exists()


def test_the_provider_of_the_company_may_say_nothing_about_an_address(come):
    assert come("oidc", verified=None)[1] == "/inbox"
    assert User.objects.get().email == "pat@example.com"


@pytest.mark.parametrize("verified", [None, False])
def test_nobody_takes_the_address_of_the_administrator_without_a_check(come, verified):
    assert come(email="Boss@example.com", verified=verified)[1] == "/sign-in?refused=true"
    assert not User.objects.exists()
    come(email="Boss@example.com", verified=True)
    assert "instance:admin" in scopes_effective(user=User.objects.get(), project="", environment="")


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_a_newcomer_creates_projects_and_somebody_who_was_added_does_not(come, provider):
    user_create(email="added@example.com")
    for email in ("pat@example.com", "added@example.com"):
        assert come(provider, email, verified=True)[1] == "/inbox"
    scopes = {user.email: scopes_outside(user=user) for user in User.objects.all()}
    assert scopes == {"pat@example.com": ["project:create"], "added@example.com": []}


class TestClosedSignUp:
    @pytest.fixture(autouse=True)
    def closed(self, settings):
        settings.DATENSTRECKE_SIGN_UP = False

    @pytest.mark.parametrize("provider", PUBLIC)
    def test_a_stranger_gets_no_account(self, come, provider):
        assert come(provider, verified=True)[1] == "/sign-in?refused=true"
        assert not User.objects.exists()

    @pytest.mark.parametrize("provider", PUBLIC)
    def test_who_was_added_comes_in(self, come, provider):
        user_create(email="pat@example.com")
        assert come(provider, verified=True)[1] == "/inbox"

    def test_the_company_decides_about_its_own_people(self, come):
        assert come("oidc")[1] == "/inbox"
        # An administrator decides what they may do here.
        assert scopes_effective(user=User.objects.get(), project="", environment="") == []

    def test_the_administrator_comes_in_first(self, come):
        assert come("google", email="Boss@example.com", verified=False)[1] == "/sign-in?refused=true"
        assert come("google", email="Boss@example.com", verified=True)[1] == "/inbox"


def test_the_operator_can_vouch_for_the_provider_of_the_company_only(come, settings):
    company = settings.SOCIALACCOUNT_PROVIDERS["openid_connect"]["APPS"][0]
    company["settings"]["verified_email"] = True
    assert come("google", email="boss@example.com")[1] == "/sign-in?refused=true"
    come(email="boss@example.com")
    assert scopes_effective(user=User.objects.get(), project="", environment="")


@pytest.mark.parametrize("process", ["connect", "redirect", "anything"])
@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_a_provider_only_signs_in(come, provider, process):
    """An account there that is connected to the one of a session would open it for good."""
    client = Client()
    client.force_login(user_create(email="pat@example.com", password="correct-horse"))
    end = come(provider, "other@example.com", verified=True, client=client, process=f"&process={process}")[1]
    assert end == "/sign-in?refused=true"
    assert not SocialAccount.objects.exists()
    assert not User.objects.filter(email="other@example.com").exists()


def test_an_address_that_nobody_checked_leads_nobody_astray(come):
    """GitHub also names the addresses that somebody has only typed in."""
    typed = [{"email": "boss@example.com", "primary": False, "verified": False}]
    stranger, _ = come("github", "stranger@example.com", verified=True, emails=typed)
    boss, end = come("oidc", "boss@example.com", verified=True)
    assert end == "/inbox"
    for client, email, admin in ((boss, "boss@example.com", True), (stranger, "stranger@example.com", False)):
        session = client.get(reverse("api:authentication:session-get")).json()
        assert session["user"]["email"] == email
        assert ("instance:admin" in session["instance_scopes"]) == admin


def test_an_address_that_was_kept_unchecked_before_counts_for_nothing(come):
    """Earlier versions kept every address that GitHub named."""
    stranger = user_create(email="stranger@example.com")
    EmailAddress.objects.create(user=stranger, email="boss@example.com", verified=False)
    boss, end = come("oidc", "boss@example.com", verified=True)
    assert end == "/inbox"
    assert boss.get(reverse("api:authentication:session-get")).json()["user"]["email"] == "boss@example.com"


def test_the_address_of_the_account_comes_before_any_other(come, shop):
    """Members are added by it, also when somebody has it as a second one at a provider."""
    second = [{"email": "work@example.com", "primary": False, "verified": True}]
    come("github", "pat@example.com", verified=True, emails=second)
    assert come("google", "work@example.com", verified=True)[1] == "/inbox"
    assert User.objects.filter(email__endswith="@example.com").exclude(email="owner@example.com").count() == 1
    BindingFactory(user=user_create(email="work@example.com"), role_name="viewer", project=shop)
    client, _ = come("gitlab", "work@example.com", verified=True)
    assert client.get(reverse("api:authentication:session-get")).json()["user"]["email"] == "work@example.com"


def bearer(user, project):
    BindingFactory(user=user, role_name="viewer", project=project)
    _, secret = token_create(owner=user, project=project, name="ci", scopes=["project:read"], days=365)
    return APIClient(headers={"Authorization": f"Bearer {secret}"})


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_whoever_signed_up_with_the_address_of_somebody_else_keeps_no_token(come, shop, provider):
    """Up to version 0.6, nobody checked the address of a sign-up. The password and the sessions end as well."""
    early = user_create(email="pat@example.com", password="correct-horse")
    token, session = bearer(early, shop), Client()
    session.force_login(early)
    project = reverse("api:projects:project-get", args=["shop"])
    assert (token.get(project).status_code, session.get(project).status_code) == (200, 200)
    pat, _ = come(provider, verified=True)
    assert (token.get(project).status_code, session.get(project).status_code) == (401, 401)
    assert pat.get(project).status_code == 200
    assert AuditEntry.objects.get(operation="access_revoke").target == "tokens ci"


@pytest.mark.parametrize(("email", "verified"), [("pat@example.com", False), ("boss@example.com", None)])
def test_whoever_took_an_address_at_a_provider_before_loses_the_account_to_its_owner(come, shop, email, verified):
    """Earlier versions made an account for an address that nobody had checked."""
    early = user_create(email=email)
    SocialAccount.objects.create(user=early, provider="oidc", uid="7")
    token, taken = bearer(early, shop), come("oidc", email, verified=verified, sub="7")[0]
    session = reverse("api:authentication:session-get")
    assert taken.get(session).json()["user"]["email"] == email
    owner, _ = come("google", email, verified=True)
    assert owner.get(session).json()["user"]["email"] == email
    assert taken.get(session).json()["user"] is None
    assert token.get(reverse("api:projects:project-get", args=["shop"])).status_code == 401
    assert come("oidc", email, verified=verified, sub="7")[1] == "/sign-in?refused=true"


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_a_provider_takes_nothing_from_who_has_signed_up_with_a_link(come, settings, provider):
    """The mail has shown that the address is theirs, so nobody else has chosen the password."""
    apps, settings.SOCIALACCOUNT_PROVIDERS = settings.SOCIALACCOUNT_PROVIDERS, {**NONE}
    secret = signing.dumps("pat@example.com", salt=SALT)
    pat = account_create(secret=secret, name="Pat Doe", password="correct-horse")
    settings.SOCIALACCOUNT_PROVIDERS = apps
    client, end = come(provider, verified=True)
    assert (end, client.get(reverse("api:authentication:session-get")).json()["user"]["id"]) == ("/inbox", str(pat.id))
    pat.refresh_from_db()
    assert pat.check_password("correct-horse")


def test_a_second_provider_ends_nothing_that_the_owner_has(come, shop):
    """The first one has checked the address, or it is the one of the company and says nothing about it."""
    for first in (True, None):
        SocialAccount.objects.all().delete()
        User.objects.filter(email="pat@example.com").delete()
        come("oidc", verified=first)
        token = bearer(User.objects.get(email="pat@example.com"), shop)
        assert come("google", verified=True)[1] == "/inbox"
        assert token.get(reverse("api:projects:project-get", args=["shop"])).status_code == 200
        assert come("oidc", verified=first)[1] == "/inbox"


def test_the_administrator_loses_nothing_to_a_second_provider(come, shop):
    boss = instance_admin_setup(email="boss@example.com", password="of-the-operator")
    come("github", "boss@example.com", verified=True)
    token = bearer(boss, shop)
    assert come("google", "boss@example.com", verified=True)[1] == "/inbox"
    assert token.get(reverse("api:projects:project-get", args=["shop"])).status_code == 200
    assert SocialAccount.objects.filter(user=boss).count() == 2


@pytest.mark.parametrize("provider", ["oidc", *PUBLIC])
def test_an_address_that_only_looks_like_another_one_opens_nothing(come, provider):
    """It is another mailbox, so whoever has it can prove it at a provider."""
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    assert come(provider, "bo\u017fs@example.com", verified=True)[1] == "/sign-in?refused=true"
    assert not SocialAccount.objects.exists()
    assert User.objects.count() == 1


def test_a_letter_that_becomes_another_one_as_a_small_one_opens_nothing(come):
    """allauth has made it a small one before anybody sees it."""
    user_create(email="kim@example.com", password="correct-horse")
    assert come("google", "\u212aim@example.com", verified=True)[1] == "/sign-in?refused=true"
    assert come("google", "Kim@example.com", verified=True)[1] == "/inbox"


def test_nobody_becomes_the_administrator_with_a_new_address_that_looks_like_theirs(come):
    come("google", "stranger@example.com", verified=True)
    assert come("google", "bo\u017fs@example.com", verified=True)[1] == "/sign-in?refused=true"
    assert scopes_outside(user=User.objects.get()) == ["project:create"]


class TestSecondFactor:
    @pytest.fixture(autouse=True)
    def pat(self, roles):
        pat = user_create(email="pat@example.com", password="correct-horse")
        SecondFactor.objects.create(user=pat, key="JBSWY3DPEHPK3PXP", confirmed_at=timezone.now())
        return pat

    @pytest.mark.parametrize("provider", PUBLIC)
    def test_the_mailbox_alone_is_no_way_around_it(self, come, pat, shop, provider):
        """Whoever reads the mail of a person can make an account at a public provider with it."""
        token = bearer(pat, shop)
        client, end = come(provider, verified=True)
        assert end == "/sign-in?refused=second-factor"
        assert client.get(reverse("api:authentication:session-get")).json()["user"] is None
        pat.refresh_from_db()
        assert pat.check_password("correct-horse")
        assert (SecondFactor.objects.count(), SocialAccount.objects.count()) == (1, 0)
        assert token.get(reverse("api:projects:project-get", args=["shop"])).status_code == 200

    def test_the_provider_of_the_company_takes_its_place(self, come, pat):
        assert come("oidc", verified=True)[1] == "/inbox"
        pat.refresh_from_db()
        assert not pat.has_usable_password()
        assert not SecondFactor.objects.exists()

    def test_without_passwords_a_provider_is_the_only_way(self, come, settings):
        settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
        assert come("google", verified=True)[1] == "/inbox"

    def test_a_provider_that_was_there_before_goes_on(self, come, pat):
        SocialAccount.objects.create(user=pat, provider="google", uid="1")
        assert come("google", verified=True)[1] == "/inbox"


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
