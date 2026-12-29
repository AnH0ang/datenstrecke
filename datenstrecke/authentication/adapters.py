from typing import Any, NoReturn

import structlog
from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthProcess
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import F
from django.http import Http404, HttpRequest
from django.shortcuts import redirect

from datenstrecke.authentication.selectors import address_denied
from datenstrecke.authentication.services import address_prove
from datenstrecke.users.models import User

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

    def pre_social_login(self, request: HttpRequest, sociallogin: Any) -> None:
        """A provider is a way to sign in and nothing else. allauth can also connect an account there with the one that
        is signed in, which then opens it for good, whatever its owner does about the password."""
        if sociallogin.state.get("process") != AuthProcess.LOGIN:
            logger.warning("sign-in failed", provider=sociallogin.account.provider, reason="not a sign-in")
            raise ImmediateHttpResponse(redirect("socialaccount_login_cancelled"))
        # allauth keeps every address that a provider names, and finds accounts by them. One that the provider has not
        # checked may belong to anybody, so only the one of the account is kept. Earlier versions kept them all, and
        # those go when their real owner comes.
        own = (sociallogin.user.email or "").lower()
        addresses = [item for item in sociallogin.email_addresses if item.verified or item.email.lower() == own]
        sociallogin.email_addresses = addresses
        proven = [address.email.lower() for address in addresses if address.verified]
        EmailAddress.objects.filter(email__in=proven, verified=False).exclude(user__email=F("email")).delete()
        # A provider account that is new here, and that leads to somebody by the address.
        if sociallogin.account.pk is None and (found := self.authenticate_by_email(sociallogin)):
            address_prove(user=sociallogin.user, email=found[1])

    def authenticate_by_email(self, sociallogin: Any) -> tuple[User, str] | None:
        """The account with an address that the provider has checked: the one that has it, or else one whose own
        provider has checked it as well."""
        for email in [address.email for address in sociallogin.email_addresses if address.verified]:
            owner = User.objects.filter(email=email.lower(), kind=User.Kind.PERSON).first()
            known = EmailAddress.objects.filter(email=email.lower(), verified=True).select_related("user").first()
            if found := owner or (known and known.user):
                return found, email
        return None

    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any) -> bool:
        return True

    def is_auto_signup_allowed(self, request: HttpRequest, sociallogin: Any) -> bool:
        """Members are added by their address, so nobody may come with one that is not theirs. The provider of the
        company may say nothing about it, but not that nobody has checked it. For the administrator, it has to check."""
        account, email = sociallogin.account, (sociallogin.user.email or "").lower()
        if email in {address.email.lower() for address in sociallogin.email_addresses if address.verified}:
            return True
        silent = account.provider == "oidc" and not address_denied(account=account)
        if silent and email != settings.DATENSTRECKE_ADMIN_EMAIL.lower():
            return True
        logger.warning("sign-in failed", provider=account.provider, reason="the address is not verified")
        return False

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
