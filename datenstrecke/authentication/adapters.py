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

from datenstrecke.authentication.selectors import address_denied, address_imitates, second_factor_needed
from datenstrecke.authentication.services.accounts import account_welcome, address_prove
from datenstrecke.common.utils import email_normalize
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
            self.refuse(sociallogin, reason="not a sign-in")
        if address_imitates(login=sociallogin):
            self.refuse(sociallogin, reason="the address has a letter that looks like another one")
        # allauth keeps every address that a provider names, and finds accounts by them. One that the provider has not
        # checked may belong to anybody, so only the one of the account is kept. Earlier versions kept them all, and
        # those go when their real owner comes.
        own = email_normalize(sociallogin.user.email or "")
        addresses = [
            item for item in sociallogin.email_addresses if item.verified or email_normalize(item.email) == own
        ]
        sociallogin.email_addresses = addresses
        proven = [address.email.lower() for address in addresses if address.verified]
        EmailAddress.objects.filter(email__in=proven, verified=False).exclude(user__email=F("email")).delete()
        # A provider account that is new here, and that leads to somebody by the address.
        if sociallogin.account.pk is None and (found := self.authenticate_by_email(sociallogin)):
            if sociallogin.account.provider != "oidc" and second_factor_needed(user=sociallogin.user):
                # Whoever reads the mail of a person can make an account at such a provider.
                self.refuse(sociallogin, reason="the account has a second factor", to="/sign-in?refused=second-factor")
            address_prove(user=sociallogin.user, email=found[1])

    def refuse(self, sociallogin: Any, *, reason: str, to: str = "socialaccount_login_cancelled") -> NoReturn:
        """Back to the sign-in page, because allauth would show one of its own. The operator finds the reason in the
        log."""
        logger.warning("sign-in failed", provider=sociallogin.account.provider, reason=reason)
        raise ImmediateHttpResponse(redirect(to))

    def authenticate_by_email(self, sociallogin: Any) -> tuple[User, str] | None:
        """The account with an address that the provider has checked: the one that has it, or else one whose own
        provider has checked it as well."""
        for email in [address.email for address in sociallogin.email_addresses if address.verified]:
            owner = User.objects.filter(email=email_normalize(email), kind=User.Kind.PERSON).first()
            known = EmailAddress.objects.filter(email=email.lower(), verified=True).select_related("user").first()
            if found := owner or (known and known.user):
                return found, email
        return None

    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any) -> bool:
        """Whether somebody without an account here gets one. The provider of the company knows who belongs to it, but
        anybody can have an account at a public one."""
        email = email_normalize(sociallogin.user.email or "")
        boss = email_normalize(settings.DATENSTRECKE_ADMIN_EMAIL)
        if (
            not settings.DATENSTRECKE_SIGN_UP
            and sociallogin.account.provider != "oidc"
            and (not email or email != boss)
        ):
            self.refuse(sociallogin, reason="sign-up is closed")
        return True

    def is_auto_signup_allowed(self, request: HttpRequest, sociallogin: Any) -> bool:
        """Members are added by their address, so nobody may come with one that is not theirs. The provider of the
        company may say nothing about it, but not that nobody has checked it. For the administrator, it has to check."""
        account, email = sociallogin.account, email_normalize(sociallogin.user.email or "")
        verified = {email_normalize(address.email) for address in sociallogin.email_addresses if address.verified}
        silent = account.provider == "oidc" and not address_denied(account=account)
        boss = email == email_normalize(settings.DATENSTRECKE_ADMIN_EMAIL)
        if email not in verified and (boss or not silent):
            self.refuse(sociallogin, reason="the address is not verified")
        return True

    def populate_user(self, request: HttpRequest, sociallogin: Any, data: dict[str, Any]) -> Any:
        user: Any = super().populate_user(request, sociallogin, data)
        user.email = email_normalize(user.email or "")
        user.username = user.email or sociallogin.account.uid.lower()
        return user

    def save_user(self, request: HttpRequest, sociallogin: Any, form: Any = None) -> Any:
        """Only for somebody who has no account yet. Whoever was added by the address has one."""
        user: Any = super().save_user(request, sociallogin, form)
        account_welcome(user=user)
        return user

    def on_authentication_error(
        self, request: HttpRequest, provider: Any, error: Any = None, exception: Any = None, extra_context: Any = None
    ) -> NoReturn:
        """allauth shows a page of its own and keeps the reason to itself."""
        logger.warning("sign-in failed", provider=provider.sub_id, error=error, reason=str(exception or ""))
        raise ImmediateHttpResponse(redirect("socialaccount_login_cancelled"))
