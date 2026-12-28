from dataclasses import dataclass

from django.conf import settings
from django.db.models import QuerySet
from django.urls import reverse

from datenstrecke.authentication.models import Token
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


@dataclass(frozen=True)
class Provider:
    """A way to sign in without a password."""

    id: str
    name: str
    url: str
    """Where the button of the sign-in page posts to."""


def provider_list() -> list[Provider]:
    """The providers that the operator configured, the one of the company first."""
    openid, github = (settings.SOCIALACCOUNT_PROVIDERS[kind]["APPS"] for kind in ("openid_connect", "github"))
    return [
        *(
            Provider(
                id=app["provider_id"],
                name=app["name"],
                url=reverse("openid_connect_login", args=[app["provider_id"]]),
            )
            for app in openid
        ),
        *(Provider(id="github", name=app["name"], url=reverse("github_login")) for app in github),
    ]


def sign_up_open() -> bool:
    """A provider makes the accounts itself. Next to it, a form would let anybody take a colleague's address."""
    return settings.DATENSTRECKE_PASSWORD_SIGN_IN and not provider_list()


def token_list(*, user: User) -> QuerySet[Token]:
    return Token.objects.filter(user=user).select_related("user", "project").order_by("-created_at")


def token_list_services(*, project: Project) -> QuerySet[Token]:
    return Token.objects.filter(project=project, user__kind=User.Kind.SERVICE).select_related("user", "project")
