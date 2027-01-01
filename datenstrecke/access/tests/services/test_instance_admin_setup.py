from allauth.socialaccount.models import SocialAccount

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.access.services.administrators import instance_admin_setup
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.users.services import user_create, user_password_choose


def test_the_administrator_is_made_and_kept(roles):
    made = instance_admin_setup(email="Boss@example.com", password="of-the-operator")
    assert "instance:admin" in scopes_effective(user=made, project="", environment="")
    before = made.password
    again = instance_admin_setup(email="boss@example.com", password="of-the-operator")
    assert (again, again.password) == (made, before)


def test_the_configured_password_wins(roles):
    early = user_create(email="boss@example.com", password="of-somebody-else")
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    early.refresh_from_db()
    assert early.check_password("of-the-operator")


def test_whoever_had_the_account_before_keeps_no_way_into_it(roles, shop):
    early = user_create(email="boss@example.com", password="of-the-operator")
    SocialAccount.objects.create(user=early, provider="oidc", uid="7")
    BindingFactory(user=early, project=shop, role_name="viewer")
    token_create(owner=early, project=shop, name="ci", scopes=["project:read"], days=365)
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    assert not early.tokens.exists()
    assert not SocialAccount.objects.exists()
    entry = AuditEntry.objects.get(operation="access_revoke")
    assert (entry.principal, entry.target) == ("boss@example.com", "tokens ci; accounts at oidc")


def test_the_administrator_keeps_everything_at_the_next_start(roles, shop):
    boss = instance_admin_setup(email="boss@example.com", password="of-the-operator")
    SocialAccount.objects.create(user=boss, provider="google", uid="1")
    token_create(owner=boss, project=shop, name="ci", scopes=["project:read"], days=365)
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    assert boss.tokens.exists()
    assert SocialAccount.objects.exists()
    assert not AuditEntry.objects.filter(operation="access_revoke").exists()


def test_a_password_that_the_administrator_has_chosen_stays(roles):
    boss = instance_admin_setup(email="boss@example.com", password="of-the-operator")
    user_password_choose(user=boss, password="correct-horse-battery")
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    boss.refresh_from_db()
    assert boss.check_password("correct-horse-battery")


def test_a_password_that_somebody_else_has_chosen_does_not(roles):
    """Anybody can have signed up with the address, before the operator named it."""
    early = user_create(email="boss@example.com", password="of-somebody-else")
    user_password_choose(user=early, password="correct-horse-battery")
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    early.refresh_from_db()
    assert early.check_password("of-the-operator")
