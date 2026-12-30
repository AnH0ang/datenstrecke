"""How a person gets another password, and how nobody else gets it."""

import re
from datetime import datetime, timedelta

import pytest
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services import passwords
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import service_account_create, user_create, user_password_choose

OLD, NEW = "correct-horse-battery", "staple-of-the-horse"


@pytest.fixture(autouse=True)
def pat(roles):
    cache.clear()  # The attempts of other tests.
    return user_create(email="pat@example.com", name="Pat Doe", password=OLD)


@pytest.fixture(autouse=True)
def later(monkeypatch):
    """What waits until the answer is out. `later()` does it."""
    waiting = []
    monkeypatch.setattr(passwords, "mail_later", lambda write, **values: waiting.append((write, values)))

    def work():
        while waiting:
            write, values = waiting.pop(0)
            write(**values)

    work.waiting = waiting
    return work


def post(name, client=None, **body):
    return (client or APIClient()).post(reverse(f"api:authentication:{name}"), body, format="json")


def signed_in(password=OLD):
    client = APIClient()
    assert post("session-create", client, email="pat@example.com", password=password).status_code == 200
    return client


def who(client):
    user = client.get(reverse("api:authentication:session-get")).json()["user"]
    return user and user["email"]


def code_of(response):
    assert response.status_code == 400
    return response.json()["errors"][0]["code"]


@pytest.fixture
def link(later, mailoutbox):
    """Ask for a link, and give back its secret."""

    def ask():
        post("password-forget", email="Pat@Example.com")
        later()
        return re.search(r"https://studio\.test/new-password#(\S+)", mailoutbox[-1].body)[1]

    return ask


class TestChange:
    def test_a_new_password_ends_every_other_session(self):
        here, there = signed_in(), signed_in()
        assert post("password-change", here, current=OLD, password=NEW).json() == {"changed": True}
        assert (who(here), who(there)) == ("pat@example.com", None)
        assert code_of(post("session-create", email="pat@example.com", password=OLD)) == "wrong_credentials"
        signed_in(NEW)
        assert AuditEntry.objects.filter(operation="password_change", outcome="allowed").count() == 1

    def test_it_takes_the_current_one(self, pat):
        assert code_of(post("password-change", signed_in(), current="guessed", password=NEW)) == "wrong_credentials"
        assert post("password-change", signed_in(), current=OLD, password="password").status_code == 400
        assert post("password-change", signed_in(), current=OLD, password="pat@example.com").status_code == 400
        assert post("password-change", current=OLD, password=NEW).status_code == 401
        pat.refresh_from_db()
        assert pat.check_password(OLD)

    def test_a_token_cannot_change_it(self, owner):
        owner.set_password(OLD)
        owner.save()
        _, secret = token_create(owner=owner, project=ProjectFactory(), name="ci", scopes=["run:read"], days=5)
        client = APIClient(headers={"Authorization": f"Bearer {secret}"})
        assert code_of(post("password-change", client, current=OLD, password=NEW)) == "needs_session"

    def test_somebody_from_a_provider_has_none(self, owner, client_of, settings):
        owner.set_unusable_password()
        owner.save()
        assert code_of(post("password-change", client_of(owner), current="x", password=NEW)) == "no_password"
        client, settings.DATENSTRECKE_PASSWORD_SIGN_IN = signed_in(), False
        assert code_of(post("password-change", client, current=OLD, password=NEW)) == "no_password"

    def test_a_request_from_before_undoes_no_reset(self, pat, link):
        """It has read the account while the old password was right, and comes to change it afterwards."""
        early = User.objects.get(id=pat.id)
        assert post("password-reset", secret=link(), password=NEW).status_code == 200
        with pytest.raises(ApplicationError, match="The current password is wrong"):
            passwords.password_change(user=early, current=OLD, password="chosen-by-the-thief")
        # And whoever sets a password saves nothing else of what they have read.
        early.first_name = "Old"
        user_password_choose(user=early, password="staple-of-the-horses")
        pat.refresh_from_db()
        assert (pat.first_name, pat.check_password("staple-of-the-horses")) == ("Pat", True)


class TestForgotten:
    def test_the_link_in_the_mail_sets_a_new_one(self, link, mailoutbox):
        thief, secret = signed_in(), link()
        assert mailoutbox[0].to == ["pat@example.com"]
        client = APIClient()
        assert post("password-reset", client, secret=secret, password=NEW).json() == {"changed": True}
        # Nobody is signed in by it, and nobody stays signed in.
        assert (who(client), who(thief)) == (None, None)
        signed_in(NEW)
        assert AuditEntry.objects.filter(operation="password_reset", principal="pat@example.com").exists()

    def test_tokens_go_on_working_unless_the_person_revokes_them(self, link, pat, owner):
        project = ProjectFactory()
        BindingFactory(user=pat, project=project)
        for revoke, left in ((False, 1), (True, 0)):
            pat.tokens.all().delete()
            token_create(owner=pat, project=project, name="ci", scopes=["project:read"], days=5)
            answer = post("password-reset", secret=link(), password=f"{NEW}-{revoke}", revoke_tokens=revoke)
            assert (answer.status_code, pat.tokens.count()) == (200, left)

    def test_nobody_learns_whether_an_address_has_an_account(self, later, mailoutbox, pat, django_assert_num_queries):
        user_create(email="provider@example.com")
        service_account_create(project=ProjectFactory(), name="ci")
        answers = []
        for email in ("pat@example.com", "provider@example.com", "nobody@example.com"):
            # Nothing is looked up before the answer, so its time says nothing either.
            with django_assert_num_queries(0):
                response = post("password-forget", email=email)
            answers.append((response.status_code, response.content))
        assert len(set(answers)) == 1
        assert len(later.waiting) == 3
        later()
        assert [mail.to for mail in mailoutbox] == [["pat@example.com"]]

    def test_somebody_who_was_switched_off_gets_no_link(self, later, mailoutbox, pat):
        User.objects.update(is_active=False)
        post("password-forget", email="pat@example.com")
        later()
        assert mailoutbox == []

    def test_a_link_works_once(self, link, pat):
        first, second = link(), link()
        assert post("password-reset", secret=second, password=NEW).status_code == 200
        for secret in (first, second):
            assert code_of(post("password-reset", secret=secret, password="another-horse-battery")) == "dead_link"
        pat.refresh_from_db()
        assert pat.check_password(NEW)

    def test_a_link_works_for_an_hour(self, link, monkeypatch):
        secret, now = link(), datetime.now()
        for minutes, status in ((61, 400), (59, 200)):
            monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self, m=minutes: now + timedelta(minutes=m))
            assert post("password-reset", secret=secret, password=NEW).status_code == status

    def test_a_link_opens_no_other_account(self, link, owner):
        _, _, token = link().partition(".")
        for secret in (f"{owner.id}.{token}", f"nobody.{token}", token, "."):
            assert code_of(post("password-reset", secret=secret, password=NEW)) == "dead_link"

    def test_who_knows_the_password_cannot_end_the_link(self, link, pat):
        """Otherwise a thief could sign in or change the password each time that the owner asks for a link."""
        secret, thief = link(), signed_in()
        assert post("password-change", thief, current=OLD, password="chosen-by-the-thief").status_code == 200
        assert post("password-reset", secret=secret, password=NEW).status_code == 200
        pat.refresh_from_db()
        assert (pat.check_password(NEW), who(thief)) == (True, None)

    def test_a_link_ends_with_the_password_of_the_account(self, link, pat, settings):
        """A provider takes it away, and the operator can turn passwords off."""
        secret, settings.DATENSTRECKE_PASSWORD_SIGN_IN = link(), False
        assert code_of(post("password-reset", secret=secret, password=NEW)) == "dead_link"
        settings.DATENSTRECKE_PASSWORD_SIGN_IN = True
        pat.set_unusable_password()
        pat.save()
        assert code_of(post("password-reset", secret=secret, password=NEW)) == "dead_link"

    def test_a_weak_password_leaves_the_link_alive(self, link):
        secret = link()
        assert post("password-reset", secret=secret, password="pat@example.com").status_code == 400
        assert post("password-reset", secret=secret, password=NEW).status_code == 200

    @pytest.mark.parametrize("email", ["pat@example.com", "nobody@example.com"])
    def test_an_address_gets_a_few_mails_an_hour(self, email):
        assert [post("password-forget", email=email).status_code for _ in range(6)] == [200] * 5 + [429]
        assert post("password-forget", email="other@example.com").status_code == 200

    def test_without_a_mail_server_or_passwords_it_says_what_to_do(self, settings):
        def offered():
            return APIClient().get(reverse("api:authentication:session-get")).json()["password_reset"]

        assert offered()
        settings.MAILERS = {}
        assert not offered()
        assert code_of(post("password-forget", email="pat@example.com")) == "no_mail"
        settings.DATENSTRECKE_PASSWORD_SIGN_IN = False
        assert code_of(post("password-forget", email="pat@example.com")) == "password_disabled"


def test_the_owner_hears_that_it_changed(told, link):
    client = signed_in()
    post("password-change", client, current="wrong", password=NEW)
    assert told() == []
    post("password-change", client, current=OLD, password=NEW)
    assert told() == [("pat@example.com", "Your password was changed")]
    post("password-reset", secret=link(), password=OLD)
    assert told()[-1] == ("pat@example.com", "Your password was changed")


def test_without_a_mail_server_nobody_is_told(told, settings):
    settings.MAILERS = {}
    assert post("password-change", signed_in(), current=OLD, password=NEW).status_code == 200
    assert told() == []


def test_one_client_makes_no_counts_for_addresses_beyond_its_own_limit():
    """There is room for a number of counts only, and a new one can push out an old one."""
    seen = {post("password-forget", email=f"{number}@example.com").status_code for number in range(100)}
    assert seen == {200}
    before = len(cache._cache)
    seen = {post("password-forget", email=f"more-{number}@example.com").status_code for number in range(20)}
    assert (seen, len(cache._cache)) == ({429}, before)


def test_the_mail_is_in_the_language_of_whoever_forgot_the_password(later, mailoutbox):
    address = reverse("api:authentication:password-forget")
    APIClient().post(address, {"email": "pat@example.com"}, format="json", headers={"accept-language": "de"})
    later()
    [mail] = mailoutbox
    assert mail.subject == "Wählen Sie ein neues Passwort für datenstrecke"
    assert "Der Link funktioniert einmal, 60 Minuten lang." in mail.body
    assert '<html lang="de">' in mail.alternatives[0].content
