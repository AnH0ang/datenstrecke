import pytest
from allauth.socialaccount.models import SocialAccount

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.selectors import scopes_effective
from datenstrecke.authentication.services import sign_in_record
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def signed_in(roles, settings):
    settings.DATENSTRECKE_ADMIN_EMAIL = "boss@example.com"

    def sign_in(**claims):
        user = UserFactory()
        if claims:
            SocialAccount.objects.create(user=user, provider="oidc", uid=str(user.id), extra_data=claims)
        sign_in_record(user=user)
        return user

    return sign_in


def test_a_sign_in_is_audited(signed_in):
    user = signed_in()
    entry = AuditEntry.objects.get()
    assert (entry.principal, entry.operation, entry.outcome) == (user.email, "sign_in", "allowed")


def test_groups_come_with_the_claims(signed_in):
    assert set(signed_in(groups=["ml", "ops"]).group_names) == {"ml", "ops"}
    assert signed_in(userinfo={"groups": ["ml"]}).group_names == ["ml"]
    assert signed_in(groups="ml").group_names == []


@pytest.mark.parametrize(
    ("claims", "admin"),
    [
        ({"email": "Boss@example.com", "email_verified": True}, True),
        ({"email": "boss@example.com"}, False),
        ({"email": "pat@example.com", "email_verified": True}, False),
    ],
)
def test_only_a_verified_address_makes_the_administrator(signed_in, claims, admin):
    scopes = scopes_effective(user=signed_in(**claims), project="", environment="")
    assert ("instance:admin" in scopes) == admin
