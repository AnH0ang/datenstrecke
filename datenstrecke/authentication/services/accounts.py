"""Accounts of people: how one is made, and what every sign-in leaves."""

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from datenstrecke.access.selectors import instance_admin_known
from datenstrecke.access.services import access_revoke, audit_record, instance_admin_ensure, project_creator_ensure
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.authentication.selectors import address_denied, sign_up_open
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User
from datenstrecke.users.services import group_sync, user_create, user_name_set, user_password_unset


@transaction.atomic
def account_create(*, name: str, email: str, password: str) -> User:
    """Sign up. The account can create projects, and sees those of others once somebody gives it a role."""
    if not sign_up_open():
        raise ApplicationError("Nobody can sign up here. Ask an administrator for an invitation", code="sign_up_closed")
    person = User(username=email, email=email)
    user_name_set(user=person, name=name)
    validate_password(password, user=person)
    user = user_create(name=name, email=email, password=password)
    sign_up_complete(user=user)
    return user


@transaction.atomic
def sign_up_complete(*, user: User) -> None:
    """What somebody gets who makes an account without having been added, whatever the way: they can create projects.
    With the sign-up closed, only the people of the company still come like this, and an administrator decides."""
    if settings.DATENSTRECKE_SIGN_UP:
        project_creator_ensure(user=user)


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
