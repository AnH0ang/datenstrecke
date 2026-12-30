from typing import Any

from django.conf import settings
from django.core.checks import Error, register
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import mailers


@register()
def mail_check(**options: Any) -> list[Error]:
    """A provider with a wrong name or without its key stops the start. Later, only somebody who waits for a link would
    notice."""
    try:
        for alias in settings.MAILERS:
            mailers[alias]
    except ImproperlyConfigured as error:
        hint = "Look at MAIL_PROVIDER and MAIL_OPTIONS. https://anymail.dev/en/stable/esps/ lists the providers."
        return [Error(f"No mail can go out. {error}", hint=hint, id="datenstrecke.E001")]
    return []
