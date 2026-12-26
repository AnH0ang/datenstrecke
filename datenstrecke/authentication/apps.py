from typing import Any

from django.apps import AppConfig
from django.conf import settings


class AuthenticationConfig(AppConfig):
    name = "datenstrecke.authentication"

    def ready(self) -> None:
        from django.contrib.auth.signals import user_logged_in

        from datenstrecke.authentication import schema  # noqa: F401
        from datenstrecke.authentication.adapters import signed_in
        from datenstrecke.users.services import group_sync

        def on_sign_in(sender: Any, user: Any, **kwargs: Any) -> None:
            login = kwargs.get("sociallogin")
            if login is None:
                account = user.socialaccount_set.first() if hasattr(user, "socialaccount_set") else None
                claims = account.extra_data if account else {}
            else:
                claims = login.account.extra_data
            claims = claims.get("userinfo", claims)
            groups = claims.get(settings.OIDC_GROUP_CLAIM)
            if isinstance(groups, list):
                group_sync(user=user, names=[str(name) for name in groups])
            signed_in(user=user, claims=claims)

        user_logged_in.connect(on_sign_in, weak=False, dispatch_uid="datenstrecke_sign_in")
