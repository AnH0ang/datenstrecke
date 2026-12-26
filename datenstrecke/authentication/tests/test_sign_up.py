import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry, RoleBinding
from datenstrecke.access.selectors import scopes_effective
from datenstrecke.authentication.services import token_create
from datenstrecke.integrations import temporal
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
    assert code(sign_up()) == "sign_up_closed"
    assert not User.objects.exists()


def test_there_is_no_sign_up_next_to_a_provider(roles, settings):
    """It would let anybody take the address of a colleague who has not signed in yet."""
    session = APIClient().get("/api/v1/session").json()
    assert (session["sign_up"], session["provider"]) == (True, None)
    settings.SOCIALACCOUNT_PROVIDERS = PROVIDER
    session = APIClient().get("/api/v1/session").json()
    assert (session["sign_up"], session["password_sign_in"], session["provider"]) == (False, True, "Company login")
    assert code(sign_up()) == "sign_up_closed"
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


def test_setup_takes_over_an_account_with_the_address_of_the_administrator(shop, settings):
    """Somebody may have signed up with the address before it became the administrator's."""
    settings.DATENSTRECKE_ADMIN_EMAIL = ""
    early = APIClient()
    sign_up(early, email="boss@example.com")
    user = User.objects.get(email="boss@example.com")
    BindingFactory(user=user, role_name="viewer", project=shop)
    token_create(owner=user, project=shop, name="kept", scopes=["project:read"], days=5)
    settings.DATENSTRECKE_ADMIN_EMAIL, settings.DATENSTRECKE_ADMIN_PASSWORD = "boss@example.com", "chosen-by-operator"
    call_command("setup")
    user.refresh_from_db()
    assert "instance:admin" in scopes_effective(user=user, project="", environment="")
    assert user.check_password("chosen-by-operator")
    assert not user.tokens.exists()
    assert early.get("/api/v1/session").json()["user"] is None


def test_setup_leaves_an_administrator_alone(roles, settings):
    settings.DATENSTRECKE_ADMIN_EMAIL, settings.DATENSTRECKE_ADMIN_PASSWORD = "boss@example.com", "chosen-by-operator"
    call_command("setup")
    user = User.objects.get()
    user.set_password("changed-by-the-person")
    user.save()
    call_command("setup")
    user.refresh_from_db()
    assert user.check_password("changed-by-the-person")


@pytest.mark.parametrize(
    "page", ["email", "login", "signup", "password/reset", "login/code/confirm", "3rdparty/signup"]
)
def test_the_pages_of_allauth_are_not_served(roles, page):
    """One of them let anybody take the address of the administrator."""
    client = APIClient()
    sign_up(client)
    assert client.get(f"/accounts/{page}/").status_code == 404
    assert client.post(f"/accounts/{page}/").status_code == 404


def test_attempts_are_limited(roles):
    assert [sign_up(email=f"p{number}@example.com").status_code for number in range(21)] == [200] * 20 + [429]
    assert sign_up(APIClient(HTTP_X_CLIENT_IP="203.0.113.7")).status_code == 200


def sign_in(password, email="pat@example.com", **headers):
    body = {"email": email, "password": password}
    return APIClient(**headers).post("/api/v1/session/create", body, format="json")


def test_wrong_passwords_are_limited(roles):
    sign_up()
    assert {sign_in("wrong").status_code for _ in range(19)} == {400}
    assert sign_in(PASSWORD).status_code == 200, "a right password clears the count"
    assert {sign_in("wrong", email="PAT@example.com").status_code for _ in range(20)} == {400}
    refused = sign_in(PASSWORD)
    assert refused.status_code == 429
    assert refused.json()["errors"][0]["detail"].startswith("Too many attempts. Try again in ")
    assert int(refused.headers["Retry-After"]) > 3000
    assert sign_in(PASSWORD, HTTP_X_CLIENT_IP="203.0.113.7").status_code == 200, "others are not locked out"


@pytest.mark.parametrize("body", [[], "text", {}, {"email": ["a"]}, {"email": None}])
def test_odd_requests_are_refused(roles, body):
    assert APIClient().post("/api/v1/session/create", body, format="json").status_code == 400
    assert APIClient().post("/api/v1/account/create", body, format="json").status_code == 400


@pytest.mark.parametrize("path", ["roles", "pools"])
def test_the_lists_of_the_installation_need_a_role(shop, path, monkeypatch):
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [])
    client = APIClient()
    sign_up(client)
    assert client.get(f"/api/v1/{path}").status_code == 403
    BindingFactory(user=User.objects.get(email="pat@example.com"), role_name="viewer", project=shop)
    assert client.get(f"/api/v1/{path}").status_code == 200


@pytest.mark.parametrize(
    "email", ["pat.o'brien@example.com", "a&b@example.com", f"{'long.' * 12}x@{'d' * 60}.{'e' * 60}.com"]
)
def test_every_valid_address_can_sign_up(roles, email):
    assert sign_up(email=email).status_code == 200
    assert sign_in(PASSWORD, email=email).status_code == 200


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
