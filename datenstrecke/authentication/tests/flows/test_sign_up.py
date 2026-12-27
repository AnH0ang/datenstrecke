import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import Role
from datenstrecke.access.selectors import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def without_provider(roles, settings):
    settings.OIDC_SERVER_URL = ""
    cache.clear()  # The attempts of other tests.


def sign_up(client=None, **values):
    body = {"name": "Pat Doe", "email": "pat@example.com", "password": PASSWORD, **values}
    return (client or APIClient()).post(reverse("api:authentication:account-create"), body, format="json")


def test_a_new_account_sees_no_project_before_it_has_a_role(shop):
    client = APIClient()
    assert sign_up(client).json()["user"]["name"] == "Pat Doe"
    assert client.get(reverse("api:projects:project-list")).json()["projects"] == []
    BindingFactory(user=User.objects.get(email="pat@example.com"), role_name="viewer", project=shop)
    assert [project["slug"] for project in client.get(reverse("api:projects:project-list")).json()["projects"]] == [
        "shop"
    ]


@pytest.mark.parametrize("change", [{"DATENSTRECKE_PASSWORD_SIGN_IN": False}, {"OIDC_SERVER_URL": "https://x.test"}])
def test_sign_up_needs_passwords_and_no_provider(settings, change):
    assert APIClient().get(reverse("api:authentication:session-get")).json()["sign_up"]
    for name, value in change.items():
        setattr(settings, name, value)
    assert not APIClient().get(reverse("api:authentication:session-get")).json()["sign_up"]
    assert sign_up().json()["errors"][0]["code"] == "sign_up_closed"


def test_sign_up_never_opens_an_account_that_exists():
    added = user_create(email="pat@example.com")
    assert sign_up(email="PAT@example.com").status_code == 400
    added.refresh_from_db()
    assert not added.has_usable_password()


def test_weak_passwords_are_refused():
    assert sign_up(password="password").status_code == 400


def test_the_address_of_the_administrator_gives_no_role_away(settings):
    settings.DATENSTRECKE_ADMIN_EMAIL, settings.DATENSTRECKE_ADMIN_PASSWORD = "boss@example.com", "of-the-operator"
    early = APIClient()
    sign_up(early, email="boss@example.com")
    assert early.get(reverse("api:authentication:session-get")).json()["instance_scopes"] == []
    call_command("setup")
    boss = User.objects.get(email="boss@example.com")
    assert "instance:admin" in scopes_effective(user=boss, project="", environment="")
    assert boss.check_password("of-the-operator")
    assert early.get(reverse("api:authentication:session-get")).json()["user"] is None


def test_nobody_can_change_an_address():
    client = APIClient()
    sign_up(client)
    assert client.post("/accounts/email/").status_code == 404


def test_attempts_are_limited():
    assert {sign_up(password="no").status_code for _ in range(100)} == {400}
    assert sign_up().status_code == 429


def test_a_member_needs_an_account_first(shop, owner, client_of):
    body = {"kind": "person", "principal": "new@example.com", "role": str(Role.objects.get(name="viewer").id)}
    refused = client_of(owner).post(reverse("api:access:member-create", args=["shop"]), body, format="json")
    assert refused.json()["errors"][0]["code"] == "unknown_person"
