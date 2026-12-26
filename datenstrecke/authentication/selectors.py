from datetime import timedelta

from django.db.models import QuerySet
from django.utils import timezone

from datenstrecke.authentication.models import Token
from datenstrecke.authentication.services import token_digest
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def token_get(*, secret: str) -> Token | None:
    token = Token.objects.select_related("user", "project").filter(digest=token_digest(secret)).first()
    if token is None or token.expired or not token.user.is_active:
        return None
    if token.last_used_at is None or token.last_used_at < timezone.now() - timedelta(minutes=1):
        Token.objects.filter(id=token.id).update(last_used_at=timezone.now())
    return token


def token_list(*, user: User) -> QuerySet[Token]:
    return Token.objects.filter(user=user).select_related("project").order_by("-created_at")


def token_list_services(*, project: Project) -> QuerySet[Token]:
    return Token.objects.filter(project=project, user__kind=User.Kind.SERVICE).select_related("user", "project")
