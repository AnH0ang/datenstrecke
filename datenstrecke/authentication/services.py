import hashlib
import secrets
from datetime import timedelta
from functools import partial

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES
from datenstrecke.access.selectors import instance_admin_known, scope_missing
from datenstrecke.access.services import access_revoke, audit_record, instance_admin_ensure, scopes_check
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.selectors import address_denied, sign_up_open
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import group_sync, user_create, user_password_unset


@transaction.atomic
def account_create(*, name: str, email: str, password: str) -> User:
    """Sign up. The account sees no project until somebody gives it a role."""
    if not sign_up_open():
        raise ApplicationError("Accounts come from the identity provider", code="sign_up_closed")
    validate_password(password)
    return user_create(name=name, email=email, password=password)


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
    if email.lower() != settings.DATENSTRECKE_ADMIN_EMAIL.lower() or instance_admin_known(user=user):
        # One that says nothing about the address goes on working, but not for somebody who becomes the administrator.
        accounts = [account for account in accounts if address_denied(account=account)]
    if user.has_usable_password() or accounts:
        user_password_unset(user=user)
        access_revoke(user=user, accounts=accounts)


@transaction.atomic
def provider_claims_apply(*, user: User, login: SocialLogin) -> None:
    """What a provider says about a person who signs in through it: the groups, and who the administrator is."""
    claims = login.account.extra_data.get("userinfo", login.account.extra_data)
    groups = claims.get(settings.OIDC_GROUP_CLAIM)
    # Anybody can make a group with any name at a public provider, and GitLab sends them along.
    if login.account.provider == "oidc" and isinstance(groups, list):
        group_sync(user=user, names=[str(name) for name in groups])
    if settings.DATENSTRECKE_ADMIN_EMAIL.lower() in {
        address.email.lower() for address in login.email_addresses if address.verified
    }:
        instance_admin_ensure(user=user)


def token_digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


@transaction.atomic
def token_create(
    *,
    owner: User,
    project: Project,
    name: str,
    scopes: list[str],
    days: int,
    actor: User | None = None,
    token: Token | None = None,
) -> tuple[Token, str]:
    """The token and its secret, which is shown once and stored as a hash. `actor` makes it for a service account, and
    may come with a `token`. What the account holds and `actor` does not stays out of reach for both."""
    scopes_check(scopes)
    for scope in scopes:
        check = partial(scope_missing, scopes=[scope], project=project)
        kinds = [kind for kind in ("prod", "dev") if not check(actor=owner, token=None, environments=kind)]
        if not kinds:
            where = "in any environment" if scope in ENVIRONMENT_SCOPES else "here"
            raise ApplicationError(f"{owner.label} does not hold {scope} {where}", code="grant_ceiling")
        if actor and any(check(actor=actor, token=token, environments=kind) for kind in kinds):
            raise ApplicationError(f"You do not hold {scope} wherever {owner.label} does", code="grant_ceiling")
    secret = f"dst_{secrets.token_urlsafe(32)}"
    maker = actor or owner
    made = Token(
        user=owner,
        project=project,
        name=name,
        prefix=secret[:10],
        digest=token_digest(secret),
        scopes=scopes,
        expires_at=timezone.now() + timedelta(days=days),
        created_by=maker if maker.kind == User.Kind.PERSON else maker.token_maker,
    )
    made.full_clean()
    made.save()
    return made, secret


@transaction.atomic
def token_revoke(*, token: Token) -> None:
    token.delete()


def token_use(*, secret: str) -> Token | None:
    """The token behind a secret, if it is still valid. Remembers when it was used last, to the minute."""
    known = Token.objects.select_related("user", "project", "created_by")
    token = known.filter(digest=token_digest(secret)).first()
    if token is None or token.expired or not token.user.is_active:
        return None
    if token.user.kind == User.Kind.SERVICE:
        token.user.token_maker = token.created_by
    if token.last_used_at is None or token.last_used_at < timezone.now() - timedelta(minutes=1):
        model_update(instance=token, fields=["last_used_at"], data={"last_used_at": timezone.now()})
    return token
