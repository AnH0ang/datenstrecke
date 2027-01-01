from typing import Any

from django.utils.translation import gettext_noop as _
from pydantic import ValidationError

from datenstrecke.connections.models import BaseBinding
from datenstrecke.connections.types import BaseConnection
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.plugins import broken_shown


def binding_fill[T: BaseBinding](*, binding: T, values: dict[str, Any]) -> T:
    """Give a binding its settings and its secrets. A secret that is left out keeps its value.

    It does so only as long as it goes to the same place. Or whoever may change a connection, but never see what it
    signs in with, could have it sent to a server of their own. An empty secret says that there is none any more.
    """
    type_name = values.pop("type", "")
    if type_name not in BaseConnection.registry:
        raise ApplicationError(
            _("Unknown connection type {type_name}{value}"),
            code="unknown_type",
            values={"type_name": type_name, "value": broken_shown()},
        )
    kind = BaseConnection.registry[type_name]
    before, kept = binding.apart() if binding.type == type_name else ({}, {})
    given = {field: values.pop(field) for field in kind.secrets if field in values}
    if any(kind.apart(values)[1].values()):
        message = _("Everybody can see the address. The password belongs into the field for it, which is encrypted")
        raise ApplicationError(message, code="invalid_connection")
    if kept and kind.leads(values) != kind.leads(before):
        if missing := sorted(kept.keys() - given.keys()):
            again = ", ".join(name.replace("_", " ") for name in missing)
            message = _("The connection leads somewhere else now, so its secrets have to be given again: {again}")
            raise ApplicationError(message, code="secrets_needed", values={"again": again})
        kept = {}
    secrets = {**kept, **{field: value for field, value in given.items() if value}}
    try:
        BaseConnection.parse({"type": type_name, **values, **secrets})
    except ValidationError as error:
        first = error.errors()[0]
        field = f"{first['loc'][-1]}: " if first["loc"] else ""
        raise ApplicationError(field + first["msg"].removeprefix("Value error, "), code="invalid_connection") from error
    binding.type, binding.config, binding.secrets = type_name, values, secrets
    binding.tested_at, binding.test_error = None, ""
    binding.full_clean()
    binding.save()
    return binding
