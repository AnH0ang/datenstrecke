import pytest
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin

from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.authentication.services.accounts import provider_claims_apply
from datenstrecke.users.services import group_sync
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def signed_in(roles, settings):
    settings.DATENSTRECKE_ADMIN_EMAIL = "Boss@example.com"

    def sign_in(provider="oidc", emails=None, **claims):
        user = UserFactory()
        group_sync(user=user, names=["before"])
        addresses = [EmailAddress(email=email, verified=verified) for email, verified in (emails or {}).items()]
        account = SocialAccount(user=user, provider=provider, uid="1", extra_data=claims)
        provider_claims_apply(user=user, login=SocialLogin(account=account, email_addresses=addresses))
        return user

    return sign_in


def test_groups_come_with_the_claims(signed_in):
    assert set(signed_in(groups=["ml", "ops"]).group_names) == {"ml", "ops"}
    assert signed_in(userinfo={"groups": ["ml"]}).group_names == ["ml"]
    assert signed_in(groups=[]).group_names == []


def test_groups_stay_when_the_provider_says_nothing_about_them(signed_in):
    assert signed_in().group_names == ["before"]
    assert signed_in(groups="ml").group_names == ["before"]


def test_groups_of_a_public_provider_do_not_count(signed_in):
    assert signed_in("gitlab", userinfo={"groups": ["ops"]}).group_names == ["before"]


@pytest.mark.parametrize(
    ("emails", "admin"),
    [
        ({"boss@example.com": True}, True),
        ({"pat@example.com": True, "boss@example.com": True}, True),
        ({"boss@example.com": False}, False),
        ({"pat@example.com": True}, False),
        ({}, False),
    ],
)
def test_only_a_verified_address_makes_the_administrator(signed_in, emails, admin):
    scopes = scopes_effective(user=signed_in(emails=emails), project="", environment="")
    assert ("instance:admin" in scopes) == admin


def test_without_an_address_nobody_becomes_the_administrator(signed_in, settings):
    settings.DATENSTRECKE_ADMIN_EMAIL = ""
    assert not scopes_effective(user=signed_in(emails={"pat@example.com": True}), project="", environment="")
