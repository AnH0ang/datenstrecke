"""The desktop app makes up a secret, a browser that is signed in makes a code, and the app signs in with both."""

import base64
import hashlib
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.models import SignInCode
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import user_create

VERIFIER = "a-secret-that-only-the-app-knows-0123456789"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


@pytest.fixture(autouse=True)
def pat(roles):
    cache.clear()  # The attempts of other tests.
    return user_create(email="pat@example.com", password="correct-horse")


@pytest.fixture
def browser(pat):
    client = APIClient()
    client.force_login(pat)
    return client


def hand_over(client, challenge=CHALLENGE):
    return client.post(reverse("api:authentication:session-hand-over"), {"challenge": challenge}, format="json")


def redeem(client, code, verifier=VERIFIER):
    body = {"code": code, "verifier": verifier}
    return client.post(reverse("api:authentication:session-redeem"), body, format="json")


def who(client):
    return client.get(reverse("api:authentication:session-get")).json()["user"]


def test_the_app_signs_in_as_the_person_in_the_browser(browser, pat):
    app, code = APIClient(), hand_over(browser).json()["code"]
    assert SignInCode.objects.get().digest != code
    AuditEntry.objects.all().delete()

    assert redeem(app, code).json()["user"]["email"] == "pat@example.com"

    assert who(app)["id"] == str(pat.id)
    assert AuditEntry.objects.get().operation == "sign_in"
    # Two sessions: each signs out alone.
    browser.post(reverse("api:authentication:session-delete"))
    assert who(browser) is None
    assert who(app)["id"] == str(pat.id)


def test_a_code_works_once(browser):
    code = hand_over(browser).json()["code"]
    assert redeem(APIClient(), code).status_code == 200
    assert redeem(APIClient(), code).json()["errors"][0]["code"] == "dead_code"


def test_a_code_without_the_secret_is_worth_nothing(browser):
    """A program that claims the links of the app gets the code, but not the secret. The code is used up then."""
    thief, code = APIClient(), hand_over(browser).json()["code"]
    assert redeem(thief, code, verifier="a-guess").json()["errors"][0]["code"] == "dead_code"
    assert who(thief) is None
    assert redeem(APIClient(), code).json()["errors"][0]["code"] == "dead_code"


def test_a_code_ends_after_a_minute_and_with_the_next_one(browser):
    first, second = hand_over(browser).json()["code"], hand_over(browser).json()["code"]
    assert redeem(APIClient(), first).status_code == 400
    SignInCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert redeem(APIClient(), second).status_code == 400


def test_a_closed_account_gets_no_session(browser, pat):
    code = hand_over(browser).json()["code"]
    pat.is_active = False
    pat.save()
    assert redeem(APIClient(), code).json()["errors"][0]["code"] == "dead_code"


def test_only_a_session_makes_a_code(pat):
    """A token opens one project with a few scopes, and a session everything that its owner may do."""
    assert hand_over(APIClient()).status_code == 401
    project = ProjectFactory()
    BindingFactory(user=pat, project=project, role_name="admin")
    _, secret = token_create(owner=pat, project=project, name="ci", scopes=["flow:write"], days=5)
    found = hand_over(APIClient(headers={"Authorization": f"Bearer {secret}"}))
    assert found.json()["errors"][0]["code"] == "needs_session"
    assert not SignInCode.objects.exists()


@pytest.mark.parametrize("challenge", ["", "short", VERIFIER + "!", CHALLENGE + "="])
def test_a_challenge_is_a_hash(browser, challenge):
    assert hand_over(browser, challenge).status_code == 400
