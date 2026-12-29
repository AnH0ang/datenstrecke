import unicodedata
from typing import Any

from django.db.models import Manager, Model, QuerySet

from datenstrecke.core.exceptions import NotFoundError


def get_object[M: Model](source: type[M] | Manager[M] | QuerySet[M], **lookup: Any) -> M:
    """One object, or a `NotFoundError`. Nothing below the API knows about HTTP, because workers call it as well."""
    objects = source._default_manager if isinstance(source, type) else source
    try:
        return objects.get(**lookup)
    except objects.model.DoesNotExist as error:
        raise NotFoundError from error


def email_normalize(email: str) -> str:
    """The one way to write an address. Django writes the name of an account like this, so without it, an address with a
    letter that only looks like another one would take the name of somebody else's account."""
    return unicodedata.normalize("NFKC", email.strip()).lower()
