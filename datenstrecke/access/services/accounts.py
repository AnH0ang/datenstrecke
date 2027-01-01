from collections.abc import Iterable

import structlog
from allauth.socialaccount.models import SocialAccount
from django.db import transaction

from datenstrecke.access.services.audit import audit_record
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@transaction.atomic
def access_revoke(*, user: User, accounts: Iterable[SocialAccount]) -> None:
    """The owner of an account has come, and somebody else may have had it before. The tokens end, and these provider
    accounts do not open it any more. Passwords and sessions are for the caller."""
    tokens, providers = [token.name for token in user.tokens.all()], [account.provider for account in accounts]
    user.tokens.all().delete()
    SocialAccount.objects.filter(id__in=[account.pk for account in accounts]).delete()
    ended = {"tokens": tokens, "accounts at": providers}
    target = "; ".join(f"{what} {', '.join(names)}" for what, names in ended.items() if names)
    audit_record(actor=user, operation="access_revoke", target=target)
    logger.warning("access of somebody else ended", user=str(user.id), tokens=tokens, providers=providers)
