from typing import Any

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.http import HttpRequest

from datenstrecke.access.services import audit_record, instance_admin_ensure


def signed_in(*, user: Any, claims: dict[str, Any]) -> None:
    """What happens at every sign-in, whatever the way. Only a provider can vouch for the administrator's address."""
    admin, email = settings.DATENSTRECKE_ADMIN_EMAIL.lower(), str(claims.get("email")).lower()
    verified = settings.OIDC_EMAIL_VERIFIED or str(claims.get("email_verified")).lower() == "true"
    if admin and admin == email and verified:
        instance_admin_ensure(user=user)
    audit_record(actor=user, operation="sign_in")


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        """The form of allauth stays closed. The Studio has its own."""
        return False


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any) -> bool:
        return True

    def populate_user(self, request: HttpRequest, sociallogin: Any, data: dict[str, Any]) -> Any:
        user: Any = super().populate_user(request, sociallogin, data)
        user.username = (user.email or sociallogin.account.uid).lower()
        return user
