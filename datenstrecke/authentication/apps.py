from typing import Any, override

from django.apps import AppConfig


class AuthenticationConfig(AppConfig):
    name = "datenstrecke.authentication"

    @override
    def ready(self) -> None:
        from django.contrib.auth.signals import user_logged_in

        from datenstrecke.authentication import schema  # noqa: F401
        from datenstrecke.authentication.services import sign_in_record

        # allauth and the endpoints of the Studio both end at Django's `login`. Only its signal sees every sign-in.
        def on_sign_in(user: Any, **_: Any) -> None:
            sign_in_record(user=user)

        user_logged_in.connect(on_sign_in, weak=False, dispatch_uid="datenstrecke_sign_in")
