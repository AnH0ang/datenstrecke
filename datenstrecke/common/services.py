from collections.abc import Mapping
from typing import Any

from django.db.models import Model


def model_update[M: Model](*, instance: M, fields: list[str], data: Mapping[str, Any]) -> tuple[M, bool]:
    """Set those of the `fields` that `data` holds, validate, and save only what changed.

    For the plain part of an update service. The second value says whether anything changed. Every other key of `data`
    is left out, so a service decides which fields its callers can reach.
    """
    changed = [name for name in fields if name in data and getattr(instance, name) != data[name]]
    for name in changed:
        setattr(instance, name, data[name])
    if changed:
        instance.full_clean()
        stamps = {"updated_at"} & {field.name for field in instance._meta.get_fields()}
        instance.save(update_fields=[*changed, *stamps])
    return instance, bool(changed)
