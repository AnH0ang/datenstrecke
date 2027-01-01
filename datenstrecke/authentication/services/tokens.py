"""Tokens for the command line and for CI."""

import hashlib
import secrets
from datetime import timedelta
from functools import partial

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES
from datenstrecke.access.selectors.scopes import scope_missing
from datenstrecke.access.services.roles import scopes_check
from datenstrecke.authentication.models import Token
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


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
            message = (
                _("{label} does not hold {scope} in any environment")
                if scope in ENVIRONMENT_SCOPES
                else _("{label} does not hold {scope} here")
            )
            raise ApplicationError(message, code="grant_ceiling", values={"label": owner.label, "scope": scope})
        if actor and any(check(actor=actor, token=token, environments=kind) for kind in kinds):
            raise ApplicationError(
                _("You do not hold {scope} wherever {label} does"),
                code="grant_ceiling",
                values={"scope": scope, "label": owner.label},
            )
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


@transaction.atomic
def token_revoke_all(*, user: User) -> None:
    """Revoke every personal token of somebody, in every project."""
    user.tokens.all().delete()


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
