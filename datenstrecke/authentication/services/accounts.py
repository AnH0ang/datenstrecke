"""Accounts of people: how one is made, and what every sign-in leaves."""

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.db import transaction

from datenstrecke.access.selectors.bindings import instance_admin_known
from datenstrecke.access.services.accounts import access_revoke
from datenstrecke.access.services.administrators import instance_admin_ensure
from datenstrecke.access.services.audit import audit_record
from datenstrecke.access.services.bindings import organization_role_ensure
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.authentication.selectors import address_denied, newcomers_create
from datenstrecke.common.utils import email_normalize
from datenstrecke.organizations.services.default_organization import organization_default_ensure
from datenstrecke.organizations.services.organizations import organization_own_ensure
from datenstrecke.users.models import User
from datenstrecke.users.services import group_sync, user_password_unset


def account_welcome(*, user: User) -> None:
    """What somebody gets who has made the account without an invitation, where that is open: an organisation of their
    own, or a place in the first one."""
    if not newcomers_create():
        return
    if settings.SIGN_UP_ORGANIZATIONS:
        organization_own_ensure(user=user)
    else:
        organization_role_ensure(user=user, organization=organization_default_ensure(), role="organization-member")


@transaction.atomic
def sign_in_record(*, user: User) -> None:
    """What happens at every sign-in, whatever the way."""
    audit_record(actor=user, operation="sign_in")


@transaction.atomic
def address_prove(*, user: User, email: str) -> None:
    """A provider that is new to an account has checked whose address it has. If nobody had done that before, somebody
    else may have opened the account with it: with a password, or through a provider that says so itself."""
    if EmailAddress.objects.filter(user=user, email=email.lower(), verified=True).exists():
        return
    accounts = list(SocialAccount.objects.filter(user=user))
    if email_normalize(email) != email_normalize(settings.DATENSTRECKE_ADMIN_EMAIL) or instance_admin_known(user=user):
        # One that says nothing about the address goes on working, but not for somebody who becomes the administrator.
        accounts = [account for account in accounts if address_denied(account=account)]
    if user.has_usable_password() or accounts:
        user_password_unset(user=user)
        SecondFactor.objects.filter(user=user).delete()
        access_revoke(user=user, accounts=accounts)


@transaction.atomic
def provider_claims_apply(*, user: User, login: SocialLogin) -> None:
    """What a provider says about a person who signs in through it: the groups, and who the administrator is."""
    claims = login.account.extra_data.get("userinfo", login.account.extra_data)
    groups = claims.get(settings.OIDC_GROUP_CLAIM)
    # Anybody can make a group with any name at a public provider, and GitLab sends them along.
    if login.account.provider == "oidc" and isinstance(groups, list):
        group_sync(user=user, names=[str(name) for name in groups])
    if email_normalize(settings.DATENSTRECKE_ADMIN_EMAIL) in {
        email_normalize(address.email) for address in login.email_addresses if address.verified
    }:
        instance_admin_ensure(user=user)
