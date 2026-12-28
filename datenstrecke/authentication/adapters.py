from typing import Any, NoReturn

import structlog
from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.core.exceptions import ObjectDoesNotExist
from django.http import Http404, HttpRequest
from django.shortcuts import redirect

logger = structlog.get_logger(__name__)


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        """The form of allauth stays closed. The Studio has its own."""
        return False


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def get_app(self, request: HttpRequest, provider: str, client_id: str | None = None) -> Any:
        """A provider that is not configured has no address, instead of one that fails."""
        try:
            return super().get_app(request, provider, client_id=client_id)
        except ObjectDoesNotExist as error:
            raise Http404 from error

    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any) -> bool:
        return True

    def is_auto_signup_allowed(self, request: HttpRequest, sociallogin: Any) -> bool:
        """Members are added by their address. At a public provider, anybody could claim to have it."""
        verified = {address.email for address in sociallogin.email_addresses if address.verified}
        return sociallogin.account.provider == "oidc" or sociallogin.user.email in verified

    def populate_user(self, request: HttpRequest, sociallogin: Any, data: dict[str, Any]) -> Any:
        user: Any = super().populate_user(request, sociallogin, data)
        user.username = (user.email or sociallogin.account.uid).lower()
        return user

    def on_authentication_error(
        self, request: HttpRequest, provider: Any, error: Any = None, exception: Any = None, extra_context: Any = None
    ) -> NoReturn:
        """allauth shows a page of its own and keeps the reason to itself."""
        logger.warning("sign-in failed", provider=provider.sub_id, error=error, reason=str(exception or ""))
        raise ImmediateHttpResponse(redirect("socialaccount_login_cancelled"))
