from typing import Any

from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError

from datenstrecke.api.throttling import ClientThrottle


class AdminSignInForm(AdminAuthenticationForm):
    """The sign-in of the Django admin, with the limit of the one of the Studio. Tries at both count together."""

    def clean(self) -> dict[str, Any]:
        if not ClientThrottle().allow_request(self.request, None):  # type: ignore[arg-type]
            raise ValidationError("Too many attempts. Try again later.")
        return super().clean()
