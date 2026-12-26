from typing import Any

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.account.utils import filter_users_by_email
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthError, AuthProcess
from django.conf import settings
from django.http import HttpRequest, HttpResponseRedirect

from datenstrecke.access.services import instance_admin_ensure
from datenstrecke.authentication.services import account_secure


def provider_signed_in(*, user: Any, addresses: list[EmailAddress]) -> None:
    """Whoever the provider knows by the address of the administrator is the administrator."""
    if settings.DATENSTRECKE_ADMIN_EMAIL.lower() in [item.email.lower() for item in addresses if item.verified]:
        instance_admin_ensure(user=user)


def turned_away(problem: str) -> HttpResponseRedirect:
    """Back to the Studio, which has the words for each problem. The pages of allauth are not served."""
    return HttpResponseRedirect(f"{settings.LOGIN_URL}?problem={problem}")


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        """The form of allauth stays closed. People sign up in the Studio, where passwords are allowed."""
        return False

    def respond_user_inactive(self, request: HttpRequest, user: Any) -> HttpResponseRedirect:
        return turned_away("inactive")


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def on_authentication_error(
        self, request: HttpRequest, provider: Any, error: Any = None, exception: Any = None, extra_context: Any = None
    ) -> None:
        raise ImmediateHttpResponse(turned_away("cancelled" if error == AuthError.CANCELLED else "failed"))

    def pre_social_login(self, request: HttpRequest, sociallogin: Any) -> None:
        if sociallogin.state.get("process", AuthProcess.LOGIN) != AuthProcess.LOGIN:
            raise ImmediateHttpResponse(turned_away("failed"))
        if sociallogin.is_existing and sociallogin.account.pk is None:
            # The provider vouches for the address of an account that somebody else may have made.
            account_secure(user=sociallogin.user)

    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any) -> bool:
        """Whoever the provider lets in gets an account, unless the address would lead to a second one."""
        address = sociallogin.user.email
        if not address:
            raise ImmediateHttpResponse(turned_away("no_address"))
        if filter_users_by_email(address):
            raise ImmediateHttpResponse(turned_away("address_taken"))
        return True

    def populate_user(self, request: HttpRequest, sociallogin: Any, data: dict[str, Any]) -> Any:
        user: Any = super().populate_user(request, sociallogin, data)
        user.username = (user.email or sociallogin.account.uid).lower()
        return user
