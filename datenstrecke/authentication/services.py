import hashlib
import secrets
from datetime import timedelta

from allauth.socialaccount.models import SocialLogin
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES
from datenstrecke.access.selectors import scope_matches, scopes_held
from datenstrecke.access.services import audit_record, instance_admin_ensure, scopes_check
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.selectors import sign_up_open
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import group_sync, user_create


@transaction.atomic
def account_create(*, name: str, email: str, password: str) -> User:
    """Sign up. The account sees no project until somebody gives it a role."""
    if not sign_up_open():
        raise ApplicationError(_("Accounts come from the identity provider"), code="sign_up_closed")
    validate_password(password)
    return user_create(name=name, email=email, password=password)


@transaction.atomic
def sign_in_record(*, user: User) -> None:
    """What happens at every sign-in, whatever the way."""
    audit_record(actor=user, operation="sign_in")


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
def token_create(*, owner: User, project: Project, name: str, scopes: list[str], days: int) -> tuple[Token, str]:
    """The token and its secret, which is shown once and stored as a hash."""
    scopes_check(scopes)
    everywhere = scopes_held(user=owner, project=project.slug, environment="")
    for scope in scopes:
        if scope not in everywhere and not scope_matches(scope=scope, patterns=everywhere):
            message = (
                _("{label} does not hold {scope} in any environment")
                if scope in ENVIRONMENT_SCOPES
                else _("{label} does not hold {scope} here")
            )
            raise ApplicationError(message, code="grant_ceiling", values={"label": owner.label, "scope": scope})
    secret = f"dst_{secrets.token_urlsafe(32)}"
    token = Token(
        user=owner,
        project=project,
        name=name,
        prefix=secret[:10],
        digest=token_digest(secret),
        scopes=scopes,
        expires_at=timezone.now() + timedelta(days=days),
    )
    token.full_clean()
    token.save()
    return token, secret


@transaction.atomic
def token_revoke(*, token: Token) -> None:
    token.delete()


def token_use(*, secret: str) -> Token | None:
    """The token behind a secret, if it is still valid. Remembers when it was used last, to the minute."""
    token = Token.objects.select_related("user", "project").filter(digest=token_digest(secret)).first()
    if token is None or token.expired or not token.user.is_active:
        return None
    if token.last_used_at is None or token.last_used_at < timezone.now() - timedelta(minutes=1):
        model_update(instance=token, fields=["last_used_at"], data={"last_used_at": timezone.now()})
    return token
