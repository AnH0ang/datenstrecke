from dataclasses import dataclass
from unicodedata import normalize

from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.db.models import QuerySet
from django.urls import reverse

from datenstrecke.authentication.models import SecondFactor, Token
from datenstrecke.integrations.mail import mail_ready
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


@dataclass(frozen=True)
class Provider:
    """A way to sign in without a password."""

    id: str
    name: str
    url: str
    """Where the button of the sign-in page posts to."""
    sign_up: bool
    """Whether it also lets in who has no account yet. The one of the company knows who belongs to it."""


def provider_list() -> list[Provider]:
    """The providers that the operator configured, the one of the company first."""
    openid, github = (settings.SOCIALACCOUNT_PROVIDERS[kind]["APPS"] for kind in ("openid_connect", "github"))
    return [
        *(
            Provider(
                id=app["provider_id"],
                name=app["name"],
                url=reverse("openid_connect_login", args=[app["provider_id"]]),
                sign_up=app["provider_id"] == "oidc" or settings.DATENSTRECKE_SIGN_UP,
            )
            for app in openid
        ),
        *(
            Provider(id="github", name=app["name"], url=reverse("github_login"), sign_up=settings.DATENSTRECKE_SIGN_UP)
            for app in github
        ),
    ]


def sign_up_open() -> bool:
    """Whether anybody can make an account with a password. It takes a mail, because without the link in it, somebody
    could take the address of a colleague. Where the company has a provider, that one decides who comes in."""
    company = any(provider.id == "oidc" for provider in provider_list())
    return settings.DATENSTRECKE_SIGN_UP and password_reset_open() and not company


def newcomers_create() -> bool:
    """Whether somebody whom nobody has added can create projects. Where the sign-up is closed, an account can still
    come from the provider of the company, and an administrator decides what it may do."""
    return settings.DATENSTRECKE_SIGN_UP and settings.DATENSTRECKE_SIGN_UP_PROJECTS


def strangers_welcome() -> bool:
    """Whether a role is enough for anybody with an e-mail address to come in. The provider of the company also has to
    know them."""
    return settings.DATENSTRECKE_PASSWORD_SIGN_IN or any(provider.id != "oidc" for provider in provider_list())


def password_reset_open() -> bool:
    """Whether a link for a new password can reach the person who forgot theirs."""
    return settings.DATENSTRECKE_PASSWORD_SIGN_IN and mail_ready()


def invitations_open() -> bool:
    """Whether somebody who has never signed in can be written to, or given a link."""
    return settings.DATENSTRECKE_PASSWORD_SIGN_IN or mail_ready()


def second_factor_get(*, user: User) -> SecondFactor | None:
    """The second factor of an account, once it counts."""
    return SecondFactor.objects.filter(user=user, confirmed_at__isnull=False).first()


def second_factor_needed(*, user: User) -> bool:
    """Whether somebody signs in with a password and a code. Without a password, the provider is the way in."""
    password = settings.DATENSTRECKE_PASSWORD_SIGN_IN and user.has_usable_password()
    return bool(password and second_factor_get(user=user))


def second_factor_list() -> QuerySet[SecondFactor]:
    """Everybody who signs in with one."""
    return SecondFactor.objects.filter(confirmed_at__isnull=False).select_related("user").order_by("user__email")


def provider_says(*, account: SocialAccount, claim: str) -> list[str]:
    """What a provider says about a person, from each place where it can say it."""
    said = account.extra_data
    found = [(part or {}).get(claim) for part in (said, said.get("userinfo"), said.get("id_token"))]
    return [str(value) for value in found if value is not None]


def address_denied(*, account: SocialAccount) -> bool:
    """Whether the provider itself says that nobody has checked the address of this person. Some say nothing at all."""
    return any(said.lower() != "true" for said in provider_says(account=account, claim="email_verified"))


def address_imitates(*, login: SocialLogin) -> bool:
    """Whether a provider names an address with a letter that only looks like another one. It belongs to somebody else
    than the address without it, but both are the same here."""
    # allauth has already made every letter a small one, and some lose their difference by that.
    raw = provider_says(account=login.account, claim="email")
    return any(normalize("NFKC", email) != email for email in [*raw, *(item.email for item in login.email_addresses)])


def token_list(*, user: User) -> QuerySet[Token]:
    return Token.objects.filter(user=user).select_related("user", "project").order_by("-created_at")


def token_list_services(*, project: Project) -> QuerySet[Token]:
    return Token.objects.filter(project=project, user__kind=User.Kind.SERVICE).select_related("user", "project")
