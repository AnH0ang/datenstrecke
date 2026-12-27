import hashlib
import secrets
from datetime import timedelta
from typing import Any

from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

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
        raise ApplicationError("Accounts come from the identity provider", code="sign_up_closed")
    validate_password(password)
    return user_create(name=name, email=email, password=password)


@transaction.atomic
def sign_in_record(*, user: User) -> None:
    """What happens at every sign-in, whatever the way. Only a provider can vouch for the administrator's address."""
    account = SocialAccount.objects.filter(user=user).first()
    claims: dict[str, Any] = account.extra_data if account else {}
    claims = claims.get("userinfo", claims)
    groups = claims.get(settings.OIDC_GROUP_CLAIM)
    if isinstance(groups, list):
        group_sync(user=user, names=[str(name) for name in groups])
    admin, email = settings.DATENSTRECKE_ADMIN_EMAIL.lower(), str(claims.get("email")).lower()
    verified = settings.OIDC_EMAIL_VERIFIED or str(claims.get("email_verified")).lower() == "true"
    if admin and admin == email and verified:
        instance_admin_ensure(user=user)
    audit_record(actor=user, operation="sign_in")


def token_digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


@transaction.atomic
def token_create(*, owner: User, project: Project, name: str, scopes: list[str], days: int) -> tuple[Token, str]:
    """The token and its secret, which is shown once and stored as a hash."""
    scopes_check(scopes)
    everywhere = scopes_held(user=owner, project=project.slug, environment="")
    for scope in scopes:
        if scope not in everywhere and not scope_matches(scope=scope, patterns=everywhere):
            kind = "in any environment" if scope in ENVIRONMENT_SCOPES else "here"
            raise ApplicationError(f"{owner.label} does not hold {scope} {kind}", code="grant_ceiling")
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
