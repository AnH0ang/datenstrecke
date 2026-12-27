from django.conf import settings
from django.db.models import QuerySet

from datenstrecke.authentication.models import Token
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def sign_up_open() -> bool:
    """A provider makes the accounts itself. Next to it, a form would let anybody take a colleague's address."""
    return settings.DATENSTRECKE_PASSWORD_SIGN_IN and not settings.OIDC_SERVER_URL


def token_list(*, user: User) -> QuerySet[Token]:
    return Token.objects.filter(user=user).select_related("user", "project").order_by("-created_at")


def token_list_services(*, project: Project) -> QuerySet[Token]:
    return Token.objects.filter(project=project, user__kind=User.Kind.SERVICE).select_related("user", "project")
