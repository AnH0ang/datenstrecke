import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES
from datenstrecke.access.selectors import scope_matches, scopes_held
from datenstrecke.access.services import audit_record, scopes_check
from datenstrecke.authentication.models import Token
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

PREFIX = "dst_"
MAX_DAYS = 365


@transaction.atomic
def account_create(*, email: str, name: str, password: str) -> User:
    """A new account for whoever fills in the form. It holds no role until somebody gives it one.

    Nobody has checked that the address belongs to this person. So the form never opens an account that
    exists, which may hold roles already, nor the one that becomes the administrator at its first sign-in.
    """
    if not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
        raise ApplicationError("Sign in through the identity provider", code="password_disabled")
    email = email.lower()
    domains = [domain.strip().lower() for domain in settings.DATENSTRECKE_SIGN_UP_DOMAINS]
    if domains and email.rpartition("@")[2] not in domains:
        raise ApplicationError(f"Use an address at {' or '.join(domains)}", code="domain_not_allowed")
    taken = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists()
    if taken or email == settings.DATENSTRECKE_ADMIN_EMAIL.lower():
        raise ApplicationError(
            "This address cannot sign up. If you have an account, sign in instead", code="account_exists"
        )
    try:
        validate_password(password, User(username=email, email=email, first_name=name))
    except ValidationError as error:
        raise ValidationError({"password": error.messages}) from error
    user = user_create(email=email, name=name, password=password)
    audit_record(actor=user, operation="account_create")
    return user


def token_digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


@transaction.atomic
def token_create(*, owner: User, project: Project, name: str, scopes: list[str], days: int) -> tuple[Token, str]:
    """The token and its secret, which is shown once and stored as a hash."""
    if not 1 <= days <= MAX_DAYS:
        raise ApplicationError(f"A token lives between 1 and {MAX_DAYS} days", code="token_lifetime")
    scopes_check(scopes)
    everywhere = scopes_held(user=owner, project=project.slug, environment="")
    for scope in scopes:
        held = scope in everywhere or scope_matches(scope, everywhere)
        if not held:
            kind = "in any environment" if scope in ENVIRONMENT_SCOPES else "here"
            raise ApplicationError(f"{owner.label} does not hold {scope} {kind}", code="grant_ceiling")
    secret = PREFIX + secrets.token_urlsafe(32)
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
