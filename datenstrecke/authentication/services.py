import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES
from datenstrecke.access.selectors import scope_matches, scopes_held
from datenstrecke.access.services import scopes_check
from datenstrecke.authentication.models import Token
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User

PREFIX = "dst_"
MAX_DAYS = 365


def sign_up_open() -> bool:
    """A provider makes the accounts itself. Next to it, a form would let anybody take a colleague's address."""
    return settings.DATENSTRECKE_PASSWORD_SIGN_IN and not settings.OIDC_SERVER_URL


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
