"""Signing in with a password and a code, and what somebody with only one of the two can do."""

from base64 import b32encode
from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.services.administrators import instance_admin_setup
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.authentication.services import second_factors
from datenstrecke.authentication.services.passwords import link_owner
from datenstrecke.authentication.services.second_factors import code_at
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create, user_password_choose

PASSWORD = "correct-horse-battery"


class Clock:
    """Time only goes on when a test says so."""

    now = 1_800_000_000

    def time(self):
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(second_factors, "time", clock)
    return clock


@pytest.fixture(autouse=True)
def pat(roles):
    cache.clear()  # The attempts of other tests.
    return user_create(email="pat@example.com", name="Pat Doe", password=PASSWORD)


def post(name, client=None, args=(), **body):
    return (client or APIClient()).post(reverse(f"api:authentication:{name}", args=args), body, format="json")


def code_of(response):
    assert response.status_code == 400
    return response.json()["errors"][0]["code"]


def who(client):
    user = client.get(reverse("api:authentication:session-get")).json()["user"]
    return user and user["email"]


def half(client=None):
    """The password was right."""
    client = client or APIClient()
    response = post("session-create", client, email="pat@example.com", password=PASSWORD)
    assert response.json() == {"user": None, "second_factor": True}
    return client


def app(clock, later=0):
    """What the app of Pat shows."""
    return code_at(key=SecondFactor.objects.get(user__email="pat@example.com").key, step=clock.now // 30 + later)


@pytest.fixture
def signed_in():
    client = APIClient()
    assert post("session-create", client, email="pat@example.com", password=PASSWORD).json()["user"]
    return client


@pytest.fixture
def codes(signed_in, clock):
    """Pat turns the second factor on, and gets the recovery codes. A minute later, the app shows another code."""
    begun = post("second-factor-begin", signed_in).json()
    assert begun["picture"].startswith("data:image/svg+xml")
    assert begun["key"] == SecondFactor.objects.get().key
    found = post("second-factor-confirm", signed_in, password=PASSWORD, code=app(clock)).json()["recovery_codes"]
    clock.now += 60
    return found


def test_codes_are_those_of_the_standard():
    """The examples of RFC 6238, whose last six digits are what an app shows."""
    key = b32encode(b"12345678901234567890").decode()
    seconds = {59: "287082", 1111111109: "081804", 1234567890: "005924", 20000000000: "353130"}
    assert {at: code_at(key=key, step=at // 30) for at in seconds} == seconds


def test_the_sign_in_asks_for_a_code(codes, clock):
    client = half()
    assert who(client) is None
    assert client.get(reverse("api:projects:project-list")).status_code == 401
    assert post("session-confirm", client, code=app(clock)).json()["user"]["email"] == "pat@example.com"
    assert who(client) == "pat@example.com"


def test_turning_it_on_ends_the_sessions_from_before(signed_in, clock):
    thief = APIClient()
    post("session-create", thief, email="pat@example.com", password=PASSWORD)
    post("second-factor-begin", signed_in)
    assert who(thief) == "pat@example.com"
    post("second-factor-confirm", signed_in, password=PASSWORD, code=app(clock))
    assert (who(signed_in), who(thief)) == ("pat@example.com", None)


def test_it_counts_only_after_a_first_code(signed_in, clock):
    post("second-factor-begin", signed_in)
    wrong = post("second-factor-confirm", signed_in, password=PASSWORD, code="000000")
    assert code_of(wrong) == "wrong_code"
    assert post("session-create", email="pat@example.com", password=PASSWORD).json()["user"]
    refused = post("second-factor-confirm", signed_in, password="guessed", code=app(clock))
    assert code_of(refused) == "wrong_credentials"
    assert signed_in.get(reverse("api:authentication:second-factor-get")).json()["since"] is None


def test_the_key_is_encrypted_and_the_recovery_codes_are_hashed(codes):
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM authentication_secondfactor")
        stored = str(cursor.fetchone())
    for secret in (SecondFactor.objects.get().key, *codes, *(code.replace("-", "") for code in codes)):
        assert secret not in stored


def test_a_code_works_once(codes, clock):
    code = app(clock)
    assert post("session-confirm", half(), code=code).status_code == 200
    assert code_of(post("session-confirm", half(), code=code)) == "wrong_code"
    # Neither does the one from before, which somebody can have seen.
    assert code_of(post("session-confirm", half(), code=app(clock, -1))) == "wrong_code"
    clock.now += 30
    assert post("session-confirm", half(), code=app(clock)).status_code == 200


@pytest.mark.parametrize(("later", "status"), [(-2, 400), (-1, 200), (1, 200), (2, 400)])
def test_a_clock_may_be_off_by_half_a_minute(codes, clock, later, status):
    clock.now += 300
    assert post("session-confirm", half(), code=app(clock, later)).status_code == status


def test_a_recovery_code_works_once(codes, clock):
    client = half()
    assert len(set(codes)) == 10
    assert post("session-confirm", client, code=codes[0].upper()).status_code == 200
    assert client.get(reverse("api:authentication:second-factor-get")).json()["recovery_codes"] == 9
    assert code_of(post("session-confirm", half(), code=codes[0])) == "wrong_code"
    assert post("session-confirm", half(), code=codes[1].replace("-", " ")).status_code == 200


def fail(times):
    """Enter wrong codes of the app, each from a new session."""
    return [code_of(post("session-confirm", half(), code=f"00000{number}")) for number in range(times)]


def pause_end():
    SecondFactor.objects.update(blocked_until=second_factors.timezone.now())


def test_after_five_wrong_codes_not_even_the_right_one_works(codes, clock):
    assert fail(5) == ["wrong_code"] * 5
    response = post("session-confirm", half(), code=app(clock))
    assert code_of(response) == "too_many_codes"
    assert response.json()["errors"][0]["detail"] == "Too many wrong codes. Wait 15 minutes, or enter a recovery code"
    # Another account is not touched by it.
    user_create(email="other@example.com", password=PASSWORD)
    assert post("session-create", email="other@example.com", password=PASSWORD).json()["user"]
    pause_end()
    assert post("session-confirm", half(), code=app(clock)).status_code == 200


def test_each_pause_is_twice_as_long_until_a_good_code_comes(codes, clock, pat):
    lengths = []
    for _ in range(9):
        cache.clear()
        begun = second_factors.timezone.now()
        fail(5)
        lengths.append(round((SecondFactor.objects.get().blocked_until - begun).total_seconds() / 60))
        pause_end()
    assert lengths == [15, 30, 60, 120, 240, 480, 960, 1440, 1440]
    blocks = AuditEntry.objects.filter(operation="second_factor_block", outcome="denied", principal=pat.email)
    assert blocks.count() == 9
    assert blocks[0].target.startswith("5 wrong codes, blocked until 20")

    cache.clear()
    fail(2)
    # The person hears about it, and starts from the beginning again.
    assert post("session-confirm", half(), code=app(clock)).json()["wrong_codes"] == 47
    clock.now += 30
    assert post("session-confirm", half(), code=app(clock)).json()["wrong_codes"] == 0
    fail(5)
    assert SecondFactor.objects.get().blocked_until < second_factors.timezone.now() + timedelta(minutes=16)


def test_after_very_many_pauses_the_codes_still_count(codes, clock):
    """Twice as long for each of them is more than a time can hold at some point."""
    SecondFactor.objects.update(pauses=5000)
    client = half()
    assert [code_of(post("session-confirm", client, code="000000")) for _ in range(6)] == [
        *["wrong_code"] * 5,
        "too_many_codes",
    ]
    assert code_of(post("session-confirm", client, code=app(clock))) == "too_many_codes"


def test_where_a_wrong_code_cannot_be_counted_no_code_gets_in(codes, clock, monkeypatch):
    """Otherwise somebody could go on guessing, and the count would never reach the limit."""
    SecondFactor.objects.update(failures=second_factors.TRIES - 1)
    monkeypatch.setattr(second_factors, "PAUSE", None)
    client = half(APIClient(raise_request_exception=False))
    for code in ("000000", app(clock)):
        assert post("session-confirm", client, code=code).status_code == 500
    assert who(client) is None


def test_a_few_wrong_codes_are_nothing_to_worry_about(codes, clock):
    fail(4)
    assert post("session-confirm", half(), code=app(clock)).json()["wrong_codes"] == 0


def test_nobody_keeps_the_owner_out_with_wrong_codes(codes):
    """A recovery code works during a pause as well, and wrong ones only count for the client that sends them."""
    fail(5)
    thief = {"X-Forwarded-For": "203.0.113.66"}
    for number in range(21):
        client = half(APIClient(headers=thief))
        response = post("session-confirm", client, code=f"{number:012x}")
        assert response.status_code == (400 if number < 20 else 429)
    assert post("session-confirm", half(), code=codes[0]).json()["wrong_codes"] == 5
    # The pause is over with it.
    assert SecondFactor.objects.get().blocked_until is None


def test_a_good_code_forgives_the_wrong_ones(codes, clock):
    for _ in range(3):
        for number in range(4):
            post("session-confirm", half(), code=f"00000{number}")
        clock.now += 30
        assert post("session-confirm", half(), code=app(clock)).status_code == 200


def test_a_code_without_the_password_is_worth_nothing(codes, clock):
    assert code_of(post("session-confirm", code=app(clock))) == "start_again"
    client = half()
    clock.now += 11 * 60
    assert code_of(post("session-confirm", client, code=app(clock))) == "start_again"
    client = half()
    user_password_choose(user=User.objects.get(email="pat@example.com"), password="staple-of-the-horse")
    assert code_of(post("session-confirm", client, code=app(clock))) == "start_again"


def test_the_first_step_works_once(codes, clock):
    client = half()
    assert post("session-confirm", client, code=app(clock)).status_code == 200
    client.post(reverse("api:authentication:session-delete"))
    clock.now += 30
    assert code_of(post("session-confirm", client, code=app(clock))) == "start_again"


def test_a_new_password_by_mail_is_no_way_around_it(codes):
    user = User.objects.get(email="pat@example.com")
    secret = f"{user.id}.{default_token_generator.make_token(link_owner(user))}"
    client = APIClient()
    assert post("password-reset", client, secret=secret, password="staple-of-the-horse").status_code == 200
    assert who(client) is None
    answer = post("session-create", client, email="pat@example.com", password="staple-of-the-horse").json()
    assert answer == {"user": None, "second_factor": True}


def test_the_django_admin_is_no_way_around_it(codes):
    User.objects.update(is_staff=True, is_superuser=True)
    client = Client()
    page = client.post("/admin/login/", {"username": "pat@example.com", "password": PASSWORD})
    assert page.status_code == 200
    assert "Sign in to the Studio, then open this page again" in page.text
    assert who(client) is None
    SecondFactor.objects.all().delete()
    client.post("/admin/login/", {"username": "pat@example.com", "password": PASSWORD})
    assert who(client) == "pat@example.com"


def test_a_token_asks_for_no_code_and_changes_nothing(codes, pat):
    project = ProjectFactory()
    BindingFactory(user=pat, project=project)
    _, secret = token_create(owner=pat, project=project, name="ci", scopes=["project:read"], days=5)
    client = APIClient(headers={"Authorization": f"Bearer {secret}"})
    assert client.get(reverse("api:projects:project-get", args=[project.slug])).status_code == 200
    for name, body in (
        ("second-factor-begin", {}),
        ("second-factor-confirm", {"password": PASSWORD, "code": "1"}),
        ("second-factor-remove", {"code": "1"}),
    ):
        assert code_of(post(name, client, **body)) == "needs_session"


def test_it_is_turned_off_with_a_code(signed_in, codes, clock):
    assert code_of(post("second-factor-begin", signed_in)) == "second_factor_on"
    assert code_of(post("second-factor-remove", signed_in, code="000000")) == "wrong_code"
    assert post("second-factor-remove", signed_in, code=codes[3]).json() == {"removed": True}
    assert post("session-create", email="pat@example.com", password=PASSWORD).json()["user"]
    assert code_of(post("second-factor-remove", signed_in, code="1")) == "second_factor_off"


def test_somebody_without_a_password_has_none(owner, client_of):
    owner.set_unusable_password()
    owner.save()
    assert code_of(post("second-factor-begin", client_of(owner))) == "no_password"


def test_an_administrator_needs_a_code_for_the_own_one(owner, client_of):
    """A session that was left open is not enough."""
    SecondFactor.objects.create(user=owner, key="A", confirmed_at=second_factors.timezone.now())
    refused = post("second-factor-take", client_of(owner), args=[owner.id])
    assert code_of(refused) == "own_second_factor"
    assert SecondFactor.objects.filter(user=owner).exists()


def test_tokens_end_with_it_only_if_the_person_wants_that(signed_in, clock, pat):
    project = ProjectFactory()
    BindingFactory(user=pat, project=project)
    for revoke, left in ((False, 1), (True, 0)):
        SecondFactor.objects.all().delete()
        pat.tokens.all().delete()
        token_create(owner=pat, project=project, name="ci", scopes=["project:read"], days=5)
        post("second-factor-begin", signed_in)
        body = {"password": PASSWORD, "code": app(clock), "revoke_tokens": revoke}
        assert post("second-factor-confirm", signed_in, **body).status_code == 200
        assert (pat.tokens.count(), who(signed_in)) == (left, "pat@example.com")


def test_a_request_from_before_undoes_no_new_password(signed_in, clock, pat):
    post("second-factor-begin", signed_in)
    early = User.objects.get(id=pat.id)
    user_password_choose(user=pat, password="staple-of-the-horse")
    with pytest.raises(ApplicationError, match="The password is wrong"):
        second_factors.second_factor_confirm(user=early, password=PASSWORD, code=app(clock))
    pat.refresh_from_db()
    assert pat.check_password("staple-of-the-horse")


def test_the_owner_hears_that_it_changed(signed_in, clock, owner, client_of, pat, told):
    """Whoever is in the session of somebody else could turn on a factor of their own."""
    post("second-factor-begin", signed_in)
    recovery = post("second-factor-confirm", signed_in, password=PASSWORD, code=app(clock)).json()["recovery_codes"]
    assert told() == [("pat@example.com", "A second factor was turned on")]
    post("second-factor-remove", signed_in, code="000000")
    assert told() == []
    post("second-factor-remove", signed_in, code=recovery[0])
    assert told() == [("pat@example.com", "Your second factor was turned off")]
    SecondFactor.objects.create(user=pat, key="JBSWY3DPEHPK3PXP", confirmed_at=timezone.now())
    post("second-factor-take", client_of(owner), args=[pat.id])
    assert told() == [("pat@example.com", "Your second factor was turned off")]


def test_an_administrator_takes_it_away(codes, owner, client_of, pat):
    address = reverse("api:authentication:second-factor-list")
    assert [account["email"] for account in client_of(owner).get(address).json()["accounts"]] == ["pat@example.com"]
    stranger = client_of(user_create(email="other@example.com", password=PASSWORD))
    assert stranger.get(address).status_code == 403
    assert post("second-factor-take", stranger, args=[pat.id]).status_code == 403
    assert post("second-factor-take", client_of(owner), args=[pat.id]).json() == {"removed": True}
    assert post("second-factor-take", client_of(owner), args=[pat.id]).status_code == 404
    entry = AuditEntry.objects.get(operation="second_factor_take", outcome="allowed")
    assert (entry.principal, entry.target) == (owner.email, "pat@example.com")
    assert post("session-create", email="pat@example.com", password=PASSWORD).json()["user"]


def test_the_last_administrator_gets_in_from_the_server(codes):
    call_command("second_factor_remove", "Pat@example.com", stdout=StringIO())
    assert AuditEntry.objects.get(operation="second_factor_take").target == "on the server"
    with pytest.raises(CommandError, match="no second factor"):
        call_command("second_factor_remove", "pat@example.com")


def test_a_squatter_keeps_no_second_factor_on_the_account_of_the_administrator(codes):
    """Somebody signed up with the address, before the operator named it."""
    boss = instance_admin_setup(email="pat@example.com", password="of-the-operator")
    assert not SecondFactor.objects.exists()
    # The administrator's own one stays, also when the operator changes the password.
    SecondFactor.objects.create(user=boss, key="A", confirmed_at=second_factors.timezone.now())
    instance_admin_setup(email="pat@example.com", password="another-of-the-operator")
    assert SecondFactor.objects.exists()


def test_a_key_that_cannot_be_read_any_more_lets_nobody_in(codes, clock):
    code = app(clock)
    SecondFactor.objects.update(key="gAAAAAB-not_base32")
    assert code_of(post("session-confirm", half(), code=code)) == "wrong_code"
