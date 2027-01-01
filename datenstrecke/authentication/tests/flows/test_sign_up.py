"""How a stranger makes an account, and what an address has to prove before."""

import re

import pytest
from allauth.account.models import EmailAddress
from django.core import signing
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services import sign_ups
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def attempts(roles):
    cache.clear()  # Those of other tests.


@pytest.fixture(autouse=True)
def later(monkeypatch):
    """What waits until the answer is out. `later()` does it."""
    waiting = []
    monkeypatch.setattr(sign_ups, "mail_later", lambda write, **values: waiting.append((write, values)))

    def work():
        while waiting:
            write, values = waiting.pop(0)
            write(**values)

    work.waiting = waiting
    return work


def post(operation, client=None, language="en", **body):
    address = reverse(f"api:authentication:{operation}")
    return (client or APIClient()).post(address, body, format="json", headers={"accept-language": language})


def session_of(client):
    return client.get(reverse("api:authentication:session-get")).json()


def code_of(response):
    assert response.status_code == 400
    return response.json()["errors"][0]["code"]


@pytest.fixture
def link(later, mailoutbox):
    """Ask for a link, and give back its secret."""

    def ask(email="Pat@Example.com"):
        assert post("sign-up-begin", email=email).json() == {"asked": True}
        later()
        return re.search(r"https://studio\.test/sign-up/confirm#(\S+)", mailoutbox[-1].body)[1]

    return ask


@pytest.fixture
def sign_up(link):
    def call(client=None, email="pat@example.com", **values):
        return post(
            "account-create", client, **{"secret": link(email), "name": "Pat Doe", "password": PASSWORD, **values}
        )

    return call


def test_an_account_begins_with_the_link_in_the_mail(link, mailoutbox):
    secret, client = link(), APIClient()
    [mail] = mailoutbox
    assert (mail.to, mail.subject) == (["pat@example.com"], "Confirm your e-mail address for datenstrecke")
    [(html, kind)] = mail.alternatives
    assert (kind, f'href="https://studio.test/sign-up/confirm#{secret}"' in html) == ("text/html", True)
    # Nobody has an account only because somebody has typed the address.
    assert not User.objects.exists()
    assert post("sign-up-get", secret=secret).json() == {"email": "pat@example.com"}
    made = post("account-create", client, secret=secret, name="Pat Doe", password=PASSWORD)
    assert made.json()["user"]["name"] == "Pat Doe"
    assert session_of(client)["user"]["email"] == "pat@example.com"
    assert EmailAddress.objects.filter(user__email="pat@example.com", email="pat@example.com", verified=True).exists()


def test_a_new_account_sees_no_project_of_others_before_it_has_a_role(shop, sign_up):
    client = APIClient()
    sign_up(client)
    assert client.get(reverse("api:projects:project-list")).json()["projects"] == []
    BindingFactory(user=User.objects.get(email="pat@example.com"), role_name="viewer", project=shop)
    assert [project["slug"] for project in client.get(reverse("api:projects:project-list")).json()["projects"]] == [
        "shop"
    ]


def test_a_new_account_creates_projects_of_its_own(server, sign_up):
    client = APIClient()
    sign_up(client)
    session = session_of(client)
    assert (session["sign_up_projects"], session["instance_scopes"]) == (True, ["project:create"])
    made = client.post(reverse("api:projects:project-create"), {"slug": "mine"}, format="json")
    assert (made.status_code, made.json()["slug"]) == (200, "mine")


def test_the_operator_keeps_new_accounts_from_creating_projects(settings, server, sign_up):
    settings.DATENSTRECKE_SIGN_UP_PROJECTS = False
    client = APIClient()
    sign_up(client)
    session = session_of(client)
    assert (session["sign_up_projects"], session["instance_scopes"]) == (False, [])
    for name, body in (("project-create", {"slug": "mine"}), ("demo-open", {})):
        assert client.post(reverse(f"api:projects:{name}"), body, format="json").status_code == 403


CLOSED = {
    "passwords are off": {"DATENSTRECKE_PASSWORD_SIGN_IN": False},
    "the operator has closed it": {"DATENSTRECKE_SIGN_UP": False},
    "no mail can go out": {"MAILERS": {}},
    "nobody knows the address of the Studio": {"STUDIO_URL": ""},
}


def closes(change, secret):
    """Whether a change closes the form, and every link that is on its way."""
    assert session_of(APIClient())["sign_up"]
    change()
    assert not session_of(APIClient())["sign_up"]
    assert code_of(post("sign-up-begin", email="pat@example.com")) == "sign_up_closed"
    assert code_of(post("sign-up-get", secret=secret)) == "sign_up_closed"
    assert code_of(post("account-create", secret=secret, name="Pat", password=PASSWORD)) == "sign_up_closed"
    return not User.objects.exists()


@pytest.mark.parametrize("why", CLOSED)
def test_nobody_signs_up_where(why, settings, link):
    assert closes(lambda: [setattr(settings, name, value) for name, value in CLOSED[why].items()], link())


def test_the_provider_of_the_company_decides_who_comes_in(request, link):
    assert closes(lambda: request.getfixturevalue("providers"), link())


def test_the_form_stands_next_to_a_public_provider(settings, providers, sign_up):
    settings.SOCIALACCOUNT_PROVIDERS["openid_connect"]["APPS"].pop(0)
    assert session_of(APIClient())["sign_up"]
    assert sign_up().status_code == 200


def test_a_closed_sign_up_leaves_the_provider_of_the_company_open(settings, providers):
    def welcoming():
        return [provider["id"] for provider in session_of(APIClient())["providers"] if provider["sign_up"]]

    assert welcoming() == ["oidc", "google", "gitlab", "github"]
    settings.DATENSTRECKE_SIGN_UP = False
    assert welcoming() == ["oidc"]


def test_nobody_learns_whether_an_address_has_an_account(later, mailoutbox, django_assert_num_queries):
    user_create(email="pat@example.com", password=PASSWORD)
    user_create(email="gone@example.com", password=PASSWORD)
    User.objects.filter(email="gone@example.com").update(is_active=False)
    answers = []
    for email in ("PAT@example.com", "gone@example.com", "new@example.com"):
        # Nothing is looked up before the answer, so its time says nothing either.
        with django_assert_num_queries(0):
            response = post("sign-up-begin", email=email)
        answers.append((response.status_code, response.content))
    assert len(set(answers)) == 1
    later()
    # Only the owner hears about it.
    assert [(mail.to, mail.subject) for mail in mailoutbox] == [
        (["pat@example.com"], "You have an account at datenstrecke already"),
        (["new@example.com"], "Confirm your e-mail address for datenstrecke"),
    ]
    assert "sign-up/confirm" not in mailoutbox[0].body


def test_a_link_works_once(sign_up, link):
    first, second = link(), link()
    assert post("account-create", secret=second, name="Pat", password=PASSWORD).status_code == 200
    for secret in (first, second):
        assert code_of(post("sign-up-get", secret=secret)) == "dead_link"
        assert code_of(post("account-create", secret=secret, name="Thief", password="another-horse")) == "dead_link"
    assert User.objects.get().check_password(PASSWORD)


def test_a_link_works_for_a_day(link, monkeypatch):
    secret, now = link(), signing.time.time()
    for hours, status in ((25, 400), (23, 200)):
        monkeypatch.setattr(signing.time, "time", lambda later=hours: now + later * 3600)
        assert post("sign-up-get", secret=secret).status_code == status


def test_a_link_opens_no_other_address(link):
    payload, _, rest = link().partition(":")
    other = signing.dumps("boss@example.com", salt="something-else")
    for secret in (f"{other.partition(':')[0]}:{rest}", other, payload, "."):
        assert code_of(post("sign-up-get", secret=secret)) == "dead_link"


def test_who_was_added_before_gets_that_account_and_its_role(shop, sign_up):
    """The link has shown whose address it is, as a provider would."""
    added = user_create(email="pat@example.com")
    BindingFactory(user=added, role_name="viewer", project=shop)
    client = APIClient()
    assert sign_up(client).json()["user"]["id"] == str(added.id)
    assert [project["slug"] for project in client.get(reverse("api:projects:project-list")).json()["projects"]] == [
        "shop"
    ]
    # Whoever adds somebody decides what they may do.
    assert session_of(client)["instance_scopes"] == []


def test_a_weak_password_leaves_the_link_alive(link):
    secret = link()
    for password in ("password", "pat@example.com"):
        assert post("account-create", secret=secret, name="Pat Doe", password=password).status_code == 400
    assert not User.objects.exists()
    assert post("account-create", secret=secret, name="Pat Doe", password=PASSWORD).status_code == 200


def test_the_address_of_the_administrator_gives_no_role_away(settings, sign_up):
    settings.DATENSTRECKE_ADMIN_EMAIL, settings.DATENSTRECKE_ADMIN_PASSWORD = "boss@example.com", "of-the-operator"
    early = APIClient()
    sign_up(early, email="boss@example.com")
    assert session_of(early)["instance_scopes"] == ["project:create"]
    call_command("setup")
    boss = User.objects.get(email="boss@example.com")
    assert "instance:admin" in scopes_effective(user=boss, project="", environment="")
    assert boss.check_password("of-the-operator")
    assert session_of(early)["user"] is None


def test_nobody_can_change_an_address(sign_up):
    client = APIClient()
    sign_up(client)
    assert client.post("/accounts/email/").status_code == 404


def test_an_address_gets_a_few_mails_an_hour():
    """Those for a new password count as well, because they fill the same mailbox."""
    asked = [post(name, email="pat@example.com").status_code for name in ["sign-up-begin", "password-forget"] * 3]
    assert asked == [200] * 5 + [429]
    assert post("sign-up-begin", email="other@example.com").status_code == 200


def test_attempts_are_limited():
    assert {post("sign-up-begin", email=f"no address {number}").status_code for number in range(100)} == {400}
    assert post("sign-up-begin", email="pat@example.com").status_code == 429


@pytest.mark.parametrize("known", [False, True])
def test_the_mail_is_in_the_language_of_whoever_signs_up(later, mailoutbox, known):
    if known:
        user_create(email="pat@example.com", password=PASSWORD)
    assert post("sign-up-begin", language="de", email="pat@example.com").json() == {"asked": True}
    later()
    [mail] = mailoutbox
    page = mail.alternatives[0].content
    if known:
        assert mail.subject == "Sie haben schon ein Konto bei datenstrecke"
        assert "wählen Sie unter https://studio.test/forgot-password ein neues" in mail.body
    else:
        assert mail.subject == "Bestätigen Sie Ihre E-Mail-Adresse für datenstrecke"
        assert "Der Link funktioniert einmal, 24 Stunden lang." in mail.body
    assert '<html lang="de">' in page
    assert "kopieren Sie diese Adresse in Ihren Browser" in page
