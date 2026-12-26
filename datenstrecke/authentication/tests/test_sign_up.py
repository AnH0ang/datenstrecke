import pytest
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry, RoleBinding
from datenstrecke.access.selectors import scopes_effective
from datenstrecke.runs.tests.factories import BindingFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse-battery"
PROVIDER = {"openid_connect": {"APPS": [{"provider_id": "oidc", "name": "Company login"}]}}


def sign_up(client=None, **values):
    body = {"name": "Pat Doe", "email": "pat@example.com", "password": PASSWORD, **values}
    return (client or APIClient()).post("/api/v1/account/create", body, format="json")


def code(response):
    assert response.status_code == 400, response.content
    return response.json()["errors"][0]["code"]


def test_a_new_account_is_signed_in_and_sees_nothing(shop):
    client = APIClient()
    assert sign_up(client, email="Pat@Example.com").json()["user"]["email"] == "pat@example.com"
    session = client.get("/api/v1/session").json()
    assert (session["user"]["name"], session["instance_scopes"]) == ("Pat Doe", [])
    assert client.get("/api/v1/projects").json()["projects"] == []
    assert client.get("/api/v1/projects/shop").status_code == 403
    assert AuditEntry.objects.filter(principal="pat@example.com", operation="account_create").exists()
    again = APIClient().post(
        "/api/v1/session/create", {"email": "pat@example.com", "password": PASSWORD}, format="json"
    )
    assert again.status_code == 200


def test_a_role_opens_the_project(shop):
    client = APIClient()
    sign_up(client)
    BindingFactory(user=User.objects.get(email="pat@example.com"), role_name="viewer", project=shop)
    assert [project["slug"] for project in client.get("/api/v1/projects").json()["projects"]] == ["shop"]


def test_there_is_no_sign_up_without_passwords(roles, settings):
    settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
    assert code(sign_up()) == "password_disabled"
    assert not User.objects.exists()


def test_sign_up_never_opens_an_account_that_exists(shop):
    """An address is not checked, so it must not lead to the roles that somebody else was given."""
    added = user_create(email="pat@example.com")
    BindingFactory(user=added, role_name="admin", project=shop)
    client = APIClient()
    assert code(sign_up(client, email="PAT@example.com")) == "account_exists"
    assert client.get("/api/v1/session").json()["user"] is None
    added.refresh_from_db()
    assert not added.has_usable_password()


def test_sign_up_never_makes_an_administrator(roles, settings):
    settings.DATENSTRECKE_ADMIN_EMAIL = "Boss@example.com"
    assert code(sign_up(email="boss@example.com")) == "account_exists"
    assert not RoleBinding.objects.exists()
    sign_up()
    assert scopes_effective(user=User.objects.get(), project="", environment="") == []


def test_domains_limit_who_signs_up(roles, settings):
    settings.DATENSTRECKE_SIGN_UP_DOMAINS = ["Example.com", " example.org"]
    assert code(sign_up(email="pat@example.net")) == "domain_not_allowed"
    assert code(sign_up(email="pat@sub.example.com")) == "domain_not_allowed"
    assert sign_up().status_code == 200
    assert sign_up(email="pat@example.org").status_code == 200


@pytest.mark.parametrize("password", ["short-one", "password1234", "pat@example.com"])
def test_weak_passwords_are_refused(roles, password):
    response = sign_up(password=password)
    assert response.status_code == 400
    assert {error["attr"] for error in response.json()["errors"]} == {"password"}
    assert not User.objects.exists()


def test_members_need_an_account_unless_a_provider_brings_them(shop, owner, client_of, settings):
    from datenstrecke.access.models import Role

    body = {"kind": "person", "principal": "new@example.com", "role": str(Role.objects.get(name="viewer").id)}
    assert code(client_of(owner).post("/api/v1/projects/shop/members/create", body, format="json")) == "unknown_person"
    assert not User.objects.filter(email="new@example.com").exists()
    settings.SOCIALACCOUNT_PROVIDERS = PROVIDER
    assert client_of(owner).post("/api/v1/projects/shop/members/create", body, format="json").status_code == 200
