from typing import Any

from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError
from django.utils.translation import gettext

from datenstrecke.api.throttling import ClientThrottle
from datenstrecke.authentication.selectors import second_factor_get


class AdminSignInForm(AdminAuthenticationForm):
    """The sign-in of the Django admin, with the limit of the one of the Studio. Tries at both count together.

    It only knows passwords, and its session opens the Studio too.
    """

    def clean(self) -> dict[str, Any]:
        if not ClientThrottle().allow_request(self.request, None):  # type: ignore[arg-type]
            raise ValidationError(gettext("Too many attempts. Try again later."))
        return super().clean()

    def confirm_login_allowed(self, user: Any) -> None:
        super().confirm_login_allowed(user)
        if second_factor_get(user=user):
            raise ValidationError(
                gettext("This account has a second factor. Sign in to the Studio, then open this page again.")
            )
