import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.selectors import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def attempts(roles):
    cache.clear()  # Those of other tests.


def sign_up(client=None, **values):
    body = {"name": "Pat Doe", "email": "pat@example.com", "password": PASSWORD, **values}
    return (client or APIClient()).post(reverse("api:authentication:account-create"), body, format="json")


def test_a_new_account_sees_no_project_of_others_before_it_has_a_role(shop):
    client = APIClient()
    assert sign_up(client).json()["user"]["name"] == "Pat Doe"
    assert client.get(reverse("api:projects:project-list")).json()["projects"] == []
    BindingFactory(user=User.objects.get(email="pat@example.com"), role_name="viewer", project=shop)
    assert [project["slug"] for project in client.get(reverse("api:projects:project-list")).json()["projects"]] == [
        "shop"
    ]


def test_a_new_account_creates_projects_of_its_own(server):
    client = APIClient()
    sign_up(client)
    session = client.get(reverse("api:authentication:session-get")).json()
    assert (session["sign_up_projects"], session["instance_scopes"]) == (True, ["project:create"])
    made = client.post(reverse("api:projects:project-create"), {"slug": "mine"}, format="json")
    assert (made.status_code, made.json()["slug"]) == (200, "mine")


def test_the_operator_keeps_new_accounts_from_creating_projects(settings, server):
    settings.DATENSTRECKE_SIGN_UP_PROJECTS = False
    client = APIClient()
    sign_up(client)
    session = client.get(reverse("api:authentication:session-get")).json()
    assert (session["sign_up_projects"], session["instance_scopes"]) == (False, [])
    for name, body in (("project-create", {"slug": "mine"}), ("demo-open", {})):
        assert client.post(reverse(f"api:projects:{name}"), body, format="json").status_code == 403


def test_sign_up_needs_passwords(settings):
    assert APIClient().get(reverse("api:authentication:session-get")).json()["sign_up"]
    settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
    assert not APIClient().get(reverse("api:authentication:session-get")).json()["sign_up"]
    assert sign_up().json()["errors"][0]["code"] == "sign_up_closed"


def test_the_operator_closes_the_sign_up(settings):
    settings.DATENSTRECKE_SIGN_UP = False
    session = APIClient().get(reverse("api:authentication:session-get")).json()
    assert (session["sign_up"], session["password_sign_in"]) == (False, True)
    assert sign_up().json()["errors"][0]["code"] == "sign_up_closed"
    assert not User.objects.exists()


def test_a_provider_closes_the_sign_up(providers):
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
    assert early.get(reverse("api:authentication:session-get")).json()["instance_scopes"] == ["project:create"]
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
