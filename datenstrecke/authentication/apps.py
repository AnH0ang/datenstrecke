from typing import Any

from django.apps import AppConfig
from django.conf import settings


class AuthenticationConfig(AppConfig):
    name = "datenstrecke.authentication"

    def ready(self) -> None:
        from allauth.account.signals import user_logged_in as let_in_by_allauth
        from django.contrib.auth.signals import user_logged_in

        from datenstrecke.access.services import audit_record
        from datenstrecke.authentication import schema  # noqa: F401
        from datenstrecke.authentication.adapters import provider_signed_in
        from datenstrecke.users.services import group_sync

        def on_sign_in(sender: Any, user: Any, **kwargs: Any) -> None:
            """Every sign-in, whatever the way. The provider's claims are stored by then."""
            account = user.socialaccount_set.first() if hasattr(user, "socialaccount_set") else None
            claims = account.extra_data if account else {}
            groups = claims.get("userinfo", claims).get(settings.OIDC_GROUP_CLAIM)
            if isinstance(groups, list):
                group_sync(user=user, names=[str(name) for name in groups])
            audit_record(actor=user, operation="sign_in")

        def on_provider_sign_in(sender: Any, user: Any, sociallogin: Any = None, **kwargs: Any) -> None:
            if sociallogin:
                provider_signed_in(user=user, addresses=sociallogin.email_addresses)

        user_logged_in.connect(on_sign_in, weak=False, dispatch_uid="datenstrecke_sign_in")
        let_in_by_allauth.connect(on_provider_sign_in, weak=False, dispatch_uid="datenstrecke_provider_sign_in")
