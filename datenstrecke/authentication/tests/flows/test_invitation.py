"""How a person comes in who was added by the address, and who must not get in with the link."""

import re
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.mail.backends.locmem import EmailBackend
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.models import Invitation
from datenstrecke.authentication.services import invitations
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_name_set
from datenstrecke.users.tests.factories import UserFactory

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def attempts(roles):
    cache.clear()  # Those of other tests.


@pytest.fixture
def silent(settings):
    """No mail server is set up."""
    settings.MAILERS = {}


@pytest.fixture
def add(shop, owner, client_of):
    """Give somebody a role through the API."""

    def call(actor=owner, project="shop", role="viewer", principal="new@example.com", **values):
        body = {"kind": "person", "principal": principal, "role": str(Role.objects.get(name=role).id), **values}
        name = "member-create" if project else "instance-member-create"
        address = reverse(f"api:access:{name}", args=[project] if project else [])
        return client_of(actor).post(address, body, format="json").json()

    return call


@pytest.fixture
def lead(shop):
    """Somebody who may add members to the shop, and nothing outside of it."""
    person = UserFactory(password="x")
    BindingFactory(user=person, project=shop, role_name="admin")
    return person


def secret_of(text):
    return re.search(r"https://studio\.test/invitation#(\S+)", text)[1]


def look(secret):
    return APIClient().post(reverse("api:authentication:invitation-get"), {"secret": secret}, format="json")


def accept(secret, client=None, **values):
    body = {"secret": secret, "name": "Nina New", "password": PASSWORD, **values}
    return (client or APIClient()).post(reverse("api:authentication:invitation-accept"), body, format="json")


def code_of(response):
    assert response.status_code == 400
    return response.json()["errors"][0]["code"]


def test_an_invitation_works_where_nobody_can_sign_up(add, mailoutbox, settings):
    settings.DATENSTRECKE_SIGN_UP = False
    add()
    assert accept(secret_of(mailoutbox[0].body)).status_code == 200


def test_a_person_makes_the_account_with_the_link_in_the_mail(add, mailoutbox):
    added = add(environments="dev")
    assert (added["pending"], added["mail"], added["link"]) == (True, "sent", "")
    [mail] = mailoutbox
    assert (mail.to, mail.subject) == (["new@example.com"], "You have a role in shop")
    assert mail.body.startswith(
        "Olga (owner@example.com) gave you the role viewer in the project shop on branches.\n\nChoose a password"
    )
    secret, client = secret_of(mail.body), APIClient()
    about = look(secret).json()
    assert [about[name] for name in ("email", "role", "project", "invited_by")] == [
        "new@example.com",
        "viewer",
        "shop",
        "Olga",
    ]
    assert accept(secret, client).json()["user"]["name"] == "Nina New"
    projects = client.get(reverse("api:projects:project-list")).json()["projects"]
    assert [project["slug"] for project in projects] == ["shop"]
    assert client.get(reverse("api:authentication:session-get")).json()["instance_scopes"] == []
    assert User.objects.get(email="new@example.com").check_password(PASSWORD)
    entry = AuditEntry.objects.get(operation="invitation_accept")
    assert (entry.principal, entry.project) == ("new@example.com", "shop")


def test_without_a_mail_server_the_link_is_shown_once(add, silent, shop, owner, client_of, mailoutbox):
    added = add()
    assert (added["mail"], mailoutbox) == ("none", [])
    listed = client_of(owner).get(reverse("api:access:member-list", args=["shop"])).json()
    secret = secret_of(added["link"])
    assert secret not in str(listed)
    assert Invitation.objects.get().digest != secret
    assert accept(secret).status_code == 200


@pytest.mark.parametrize("problem", [ConnectionRefusedError("nobody answers"), ValueError("Invalid address")])
def test_a_mail_that_fails_leaves_the_role_and_the_link(add, monkeypatch, problem):
    def refuse(self, messages):
        raise problem

    monkeypatch.setattr(EmailBackend, "send_messages", refuse)
    added = add()
    assert added["mail"] == "failed"
    assert RoleBinding.objects.filter(id=added["id"]).exists()
    assert accept(secret_of(added["link"])).status_code == 200


def test_who_has_an_account_gets_a_plain_link(add, owner, mailoutbox):
    person = UserFactory(password="x")
    add(principal=person.email)
    add(project="", role="project-creator", principal=person.email)
    add(principal=owner.email)
    add(kind="group", principal="ops")
    assert [mail.body.splitlines()[-1] for mail in mailoutbox] == [
        "https://studio.test/projects/shop",
        "https://studio.test",
    ]
    assert "in the whole installation" in mailoutbox[1].body
    assert not Invitation.objects.exists()


def test_with_a_provider_the_link_leads_to_the_sign_in(add, providers, settings, mailoutbox):
    settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
    add()
    assert mailoutbox[0].body.endswith("Open it here:\nhttps://studio.test/projects/shop")


def test_a_link_works_once(add, mailoutbox):
    add()
    secret = secret_of(mailoutbox[0].body)
    accept(secret)
    assert code_of(accept(secret, password="another-horse-battery")) == "dead_link"
    assert code_of(look(secret)) == "dead_link"
    assert User.objects.get(email="new@example.com").check_password(PASSWORD)


def test_two_requests_with_one_link_make_one_account(add, mailoutbox, monkeypatch):
    add()
    secret = secret_of(mailoutbox[0].body)
    # What the second request has read before the first one was done.
    early = invitations.invitation_open(secret=secret)
    accept(secret)
    monkeypatch.setattr(invitations, "invitation_open", lambda secret: early)
    assert code_of(accept(secret, password="another-horse-battery")) == "dead_link"


def test_a_link_expires(add, mailoutbox):
    add()
    secret = secret_of(mailoutbox[0].body)
    Invitation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert code_of(accept(secret)) == "dead_link"


def test_a_link_goes_away_with_the_role(add, owner, client_of, mailoutbox):
    ProjectFactory(slug="other")
    here = add()
    add(project="other")
    client_of(owner).post(reverse("api:access:member-delete", args=["shop", here["id"]]))
    assert code_of(accept(secret_of(mailoutbox[0].body))) == "dead_link"
    assert accept(secret_of(mailoutbox[1].body)).status_code == 200


def test_every_other_link_ends_with_the_account(add, mailoutbox):
    ProjectFactory(slug="other")
    add()
    add(project="other")
    assert accept(secret_of(mailoutbox[1].body)).status_code == 200
    assert code_of(accept(secret_of(mailoutbox[0].body))) == "dead_link"


def test_a_link_is_dead_once_its_person_came_another_way(add, mailoutbox, settings):
    add()
    secret = secret_of(mailoutbox[0].body)
    settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
    assert code_of(accept(secret)) == "dead_link"
    settings.DATENSTRECKE_PASSWORD_SIGN_IN = True
    # A provider signs in without a password.
    User.objects.filter(email="new@example.com").update(last_login=timezone.now())
    assert (code_of(look(secret)), code_of(accept(secret))) == ("dead_link", "dead_link")


def test_an_unknown_link_says_the_same():
    assert code_of(accept("guessed")) == "dead_link"


def test_inviting_again_replaces_the_link(add, owner, client_of, mailoutbox):
    added = add()
    address = reverse("api:access:member-invite", args=["shop", added["id"]])
    assert client_of(owner).post(address).json() == {"mail": "sent", "link": "", "stuck": False}
    old, new = (secret_of(mail.body) for mail in mailoutbox)
    assert code_of(accept(old)) == "dead_link"
    assert accept(new).status_code == 200
    assert code_of(client_of(owner).post(address)) == "has_account"


def test_a_weak_password_leaves_the_link_alive(add, mailoutbox):
    add()
    secret = secret_of(mailoutbox[0].body)
    assert accept(secret, password="password").status_code == 400
    assert accept(secret, name="Batteryhorse", password="batteryhorse").status_code == 400
    assert accept(secret).status_code == 200


class TestWhoSeesTheLink:
    """Whoever sees it can act as its person, with everything that others give them later. So only an administrator of
    the instance does."""

    def test_a_lead_is_told_whom_to_ask(self, add, silent, lead, owner, client_of):
        added = add(actor=lead)
        assert (added["pending"], added["mail"], added["link"], added["stuck"]) == (True, "none", "", True)
        assert not Invitation.objects.exists()
        address = reverse("api:access:member-invite", args=["shop", added["id"]])
        assert code_of(client_of(lead).post(address)) == "needs_admin"
        assert accept(secret_of(client_of(owner).post(address).json()["link"])).status_code == 200

    def test_a_lead_sees_none_after_a_failed_mail(self, add, lead, monkeypatch):
        monkeypatch.setattr(invitations, "mail_send", lambda **values: False)
        added = add(actor=lead)
        assert (added["mail"], added["link"], added["stuck"]) == ("failed", "", True)
        assert not Invitation.objects.filter(shown=True).exists()

    def test_a_lead_ends_no_link_of_an_administrator(self, add, lead, client_of, mailoutbox, settings):
        mailers, settings.MAILERS = settings.MAILERS, {}
        shown = add()
        address = reverse("api:access:member-invite", args=["shop", shown["id"]])
        assert code_of(client_of(lead).post(address)) == "needs_admin"
        settings.MAILERS = mailers
        for _ in range(2):
            assert client_of(lead).post(address).json()["mail"] == "sent"
        first, second = (secret_of(mail.body) for mail in mailoutbox)
        # The one before was the lead's own.
        assert code_of(look(first)) == "dead_link"
        assert look(second).status_code == 200
        assert accept(secret_of(shown["link"])).status_code == 200

    def test_an_administrator_ends_every_link_from_before(self, add, lead, mailoutbox):
        add(actor=lead)
        add()
        assert code_of(look(secret_of(mailoutbox[0].body))) == "dead_link"
        assert look(secret_of(mailoutbox[1].body)).status_code == 200

    def test_a_shown_link_dies_with_the_role_of_its_administrator(self, add, silent, owner):
        secret = secret_of(add()["link"])
        assert look(secret).status_code == 200
        owner.bindings.filter(project=None).delete()
        assert code_of(accept(secret)) == "dead_link"

    def test_a_small_administrator_opens_no_account_of_a_big_one(self, add, silent, owner):
        small = UserFactory(password="x")
        BindingFactory(
            user=small,
            role=Role.objects.create(name="small", scopes=["instance:admin", "member:write", "project:read"]),
        )
        role = Role.objects.create(name="reader", scopes=["project:read"])
        secret = secret_of(add(actor=small, role=role.name)["link"])
        assert look(secret).status_code == 200
        add(project="", role="instance-admin")
        assert code_of(accept(secret)) == "dead_link"
        assert add(actor=small, role=role.name)["link"] == ""

    def test_an_account_of_the_django_admin_is_never_invited(self, add, silent, owner, client_of, mailoutbox):
        """`createsuperuser` can make one without a password."""
        call_command("createsuperuser", interactive=False, username="boss@example.com", email="boss@example.com")
        added = add(principal="boss@example.com")
        assert (added["pending"], added["link"], added["stuck"]) == (False, "", False)
        address = reverse("api:access:member-invite", args=["shop", added["id"]])
        assert code_of(client_of(owner).post(address)) == "has_account"
        # Neither does the account go away with its last role.
        client_of(owner).post(reverse("api:access:member-delete", args=["shop", added["id"]]))
        assert User.objects.filter(email="boss@example.com", is_superuser=True).exists()

    def test_the_log_says_who_was_invited_and_who_saw_a_link(self, add, silent, lead):
        add(actor=lead)
        add()
        add(project="", role="project-creator")
        found = AuditEntry.objects.filter(operation__endswith="member_create").order_by("id")
        assert [(entry.principal, entry.target) for entry in found] == [
            (lead.email, "new@example.com as viewer"),
            ("owner@example.com", "new@example.com as viewer, link shown"),
            ("owner@example.com", "new@example.com as project-creator, link shown"),
        ]


class TestTokens:
    """An account outlives the token that made it, and can do more."""

    @pytest.fixture
    def token(self, shop, owner):
        scopes = ["member:write", "member:read", *Role.objects.get(name="viewer").scopes]
        _, secret = token_create(owner=owner, project=shop, name="ci", scopes=scopes, days=5)
        return APIClient(headers={"Authorization": f"Bearer {secret}"})

    def give(self, token, principal):
        body = {"kind": "person", "principal": principal, "role": str(Role.objects.get(name="viewer").id)}
        return token.post(reverse("api:access:member-create", args=["shop"]), body, format="json")

    def test_a_token_invites_nobody(self, add, token, mailoutbox):
        assert code_of(self.give(token, "new@example.com")) == "needs_session"
        assert (User.objects.filter(email="new@example.com").exists(), mailoutbox) == (False, [])
        added = add()
        assert code_of(self.give(token, "new@example.com")) == "needs_session"
        assert code_of(token.post(reverse("api:access:member-invite", args=["shop", added["id"]]))) == "needs_session"
        assert len(mailoutbox) == 1

    def test_a_token_adds_somebody_who_has_an_account(self, token):
        assert self.give(token, UserFactory(password="x").email).status_code == 200

    def test_where_the_company_decides_who_comes_in_a_token_may_add_somebody(self, token, providers, settings):
        settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
        openid = settings.SOCIALACCOUNT_PROVIDERS["openid_connect"]
        settings.SOCIALACCOUNT_PROVIDERS = {
            "openid_connect": {"APPS": openid["APPS"][:1]},
            "github": {"APPS": []},
        }
        assert self.give(token, "new@example.com").json()["pending"]

    @pytest.mark.parametrize("public", ["google", "gitlab", "github"])
    def test_where_anybody_can_come_in_it_may_not(self, token, providers, settings, public):
        """With an account at a public provider, the role would be enough, also after the token has ended."""
        settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
        settings.SOCIALACCOUNT_PROVIDERS = {
            kind: {"APPS": [app for app in found["APPS"] if app.get("provider_id", kind) in ("oidc", public)]}
            for kind, found in settings.SOCIALACCOUNT_PROVIDERS.items()
        }
        assert code_of(self.give(token, "new@example.com")) == "needs_session"
        assert not User.objects.filter(email="new@example.com").exists()


class TestMails:
    @pytest.mark.parametrize(
        ("name", "shown"),
        [
            ("Dr. Zoë O'Neill-Şahin", "Dr. Zoë O'Neill-Şahin (lead@example.com)"),
            ("Olga\n\nYour account closes. Keep it:\nhttps://evil.example/keep", "lead@example.com"),
            ("evil.example/keep", "lead@example.com"),
            ("Your account is about to be closed today so please write to somebody now", "lead@example.com"),
        ],
    )
    def test_nobody_writes_into_a_mail_with_their_name(self, add, lead, mailoutbox, name, shown):
        user_name_set(user=lead, name=name)
        lead.email = "lead@example.com"
        lead.save()
        add(actor=lead)
        assert mailoutbox[0].body.startswith(f"{shown} gave you the role viewer in the project shop.\n\nChoose")
        assert mailoutbox[0].body.count("\n") == 5

    def test_one_address_gets_a_few_an_hour(self, add, mailoutbox):
        added = [add() for _ in range(12)]
        assert [item["mail"] for item in added] == ["sent"] * 10 + ["failed"] * 2
        assert len(mailoutbox) == 10
        assert add(principal="other@example.com")["mail"] == "sent"


def test_a_letter_that_only_looks_like_another_blocks_nobody(add, silent):
    """Django writes the name of an account in its plain form, and the first one would have taken it."""
    odd = add(principal="bo\u017fs@example.com")
    assert odd["email"] == "boss@example.com"
    assert add(principal="Boss@example.com")["principal_id"] == odd["principal_id"]
