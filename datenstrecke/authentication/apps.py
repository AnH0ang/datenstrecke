from typing import Any

from django.apps import AppConfig


class AuthenticationConfig(AppConfig):
    name = "datenstrecke.authentication"

    def ready(self) -> None:
        from allauth.account.signals import user_logged_in as provider_logged_in
        from allauth.account.signals import user_signed_up as provider_signed_up
        from django.contrib import admin
        from django.contrib.auth.signals import user_logged_in

        from datenstrecke.authentication import schema  # noqa: F401
        from datenstrecke.authentication.forms import AdminSignInForm
        from datenstrecke.authentication.services.accounts import (
            provider_claims_apply,
            sign_in_record,
            sign_up_complete,
        )

        admin.site.login_form = AdminSignInForm

        # allauth and the endpoints of the Studio both end at Django's `login`. Only its signal sees every sign-in.
        def on_sign_in(sender: Any, user: Any, **kwargs: Any) -> None:
            sign_in_record(user=user)

        # The one of allauth also knows which account of the provider it was.
        def on_provider_sign_in(sender: Any, user: Any, sociallogin: Any, **kwargs: Any) -> None:
            provider_claims_apply(user=user, login=sociallogin)

        # Only for an account that did not exist before. Somebody who was added has one already.
        def on_provider_sign_up(sender: Any, user: Any, **kwargs: Any) -> None:
            sign_up_complete(user=user)

        user_logged_in.connect(on_sign_in, weak=False, dispatch_uid="datenstrecke_sign_in")
        provider_logged_in.connect(on_provider_sign_in, weak=False, dispatch_uid="datenstrecke_provider_sign_in")
        provider_signed_up.connect(on_provider_sign_up, weak=False, dispatch_uid="datenstrecke_provider_sign_up")
