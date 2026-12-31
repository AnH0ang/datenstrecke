import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.api.throttling import ClientThrottle
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import service_account_create, user_create

BODY = {"email": "Pat@example.com", "password": "correct-horse"}


@pytest.fixture(autouse=True)
def pat(roles):
    cache.clear()  # The attempts of other tests.
    return user_create(email="pat@example.com", password="correct-horse")


def sign_in(client, **values):
    return client.post(reverse("api:authentication:session-create"), {**BODY, **values}, format="json")


def test_a_person_signs_in_and_out(pat):
    client, session = APIClient(), reverse("api:authentication:session-get")
    assert sign_in(client).json()["user"]["id"] == str(pat.id)
    assert client.get(session).json()["user"]["email"] == "pat@example.com"
    assert AuditEntry.objects.filter(operation="sign_in").count() == 1
    client.post(reverse("api:authentication:session-delete"))
    assert client.get(session).json()["user"] is None


def test_wrong_passwords_and_closed_doors(settings):
    assert sign_in(APIClient(), password="wrong").json()["errors"][0]["code"] == "wrong_credentials"
    settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
    assert sign_in(APIClient()).json()["errors"][0]["code"] == "password_disabled"


def test_nobody_gets_more_tries_with_a_header():
    """Behind an ingress that adds what it sees to what a client has sent."""
    for number in range(100):
        client = APIClient(headers={"X-Forwarded-For": f"192.0.2.{number}, 203.0.113.7, 10.0.0.1"})
        assert sign_in(client, password="wrong").status_code == 400
    assert sign_in(APIClient(headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})).status_code == 429
    assert sign_in(APIClient(headers={"X-Forwarded-For": "203.0.113.8, 10.0.0.1"})).status_code == 200


def test_nobody_gets_more_tries_through_other_clients():
    """Each address has a count, and the oldest one goes when there is no room for another."""
    for _ in range(100):
        sign_in(APIClient(headers={"X-Forwarded-For": "203.0.113.7"}), password="wrong")
    for number in range(400):
        ClientThrottle().allow_request(
            RequestFactory(REMOTE_ADDR=f"10.0.{number // 250}.{number % 250}").get("/"), None
        )
    assert sign_in(APIClient(headers={"X-Forwarded-For": "203.0.113.7"})).status_code == 429


def test_the_django_admin_has_the_same_limit(pat):
    pat.is_staff = pat.is_superuser = True
    pat.save()
    for _ in range(100):
        sign_in(APIClient(), password="wrong")
    client, right = Client(), {"username": "pat@example.com", "password": "correct-horse"}
    assert "Too many attempts" in client.post("/admin/login/", right).text
    cache.clear()
    assert client.post("/admin/login/", right).status_code == 302


def test_the_providers_are_the_buttons_of_the_sign_in_page(providers):
    found = APIClient().get(reverse("api:authentication:session-get")).json()["providers"]
    assert found == [
        {"id": "oidc", "name": "Single sign-on", "url": "/accounts/oidc/oidc/login/", "sign_up": True},
        {"id": "google", "name": "Google", "url": "/accounts/oidc/google/login/", "sign_up": True},
        {"id": "gitlab", "name": "GitLab", "url": "/accounts/oidc/gitlab/login/", "sign_up": True},
        {"id": "github", "name": "GitHub", "url": "/accounts/github/login/", "sign_up": True},
    ]


def test_a_service_account_has_no_session():
    account = service_account_create(project=ProjectFactory(), name="ci")
    account.set_password("correct-horse")
    account.username = "ci@example.com"
    account.save()
    assert sign_in(APIClient(), email="ci@example.com").json()["errors"][0]["code"] == "wrong_credentials"


def test_the_legal_pages_of_the_operator_show_without_a_sign_in(settings):
    session = reverse("api:authentication:session-get")
    found = APIClient().get(session).json()
    assert (found["imprint"], found["privacy_policy"]) == ("", "")
    settings.DATENSTRECKE_IMPRINT_URL = "https://example.com/imprint"
    settings.DATENSTRECKE_PRIVACY_URL = "https://example.com/privacy"
    found = APIClient().get(session).json()
    assert (found["imprint"], found["privacy_policy"]) == ("https://example.com/imprint", "https://example.com/privacy")
