"""How much an organisation may take."""

from dataclasses import dataclass, fields
from typing import Any

from django.conf import settings

from datenstrecke.organizations.models import Organization


@dataclass(frozen=True)
class OrganizationLimits:
    """What counts for one organisation. None is without a limit."""

    projects: int | None = None
    steps: int | None = None
    notebooks: int | None = None
    memory_gb: float | None = None
    cpus: int | None = None
    step_minutes: int | None = None
    storage_gb: float | None = None
    compute_hours: float | None = None
    model_tokens: int | None = None


LIMITS = [field.name for field in fields(OrganizationLimits)]


def limits_default() -> dict[str, Any]:
    """The limits of the installation, from `DATENSTRECKE_LIMITS`."""
    return {name: number(value) for name, value in settings.LIMITS.items()}


def number(text: str) -> int | float:
    value = float(text)
    return int(value) if value.is_integer() else value


def limits_get(*, organization: Organization) -> OrganizationLimits:
    default = limits_default()
    own: dict[str, Any] = {name: getattr(organization, f"max_{name}") for name in LIMITS}
    return OrganizationLimits(**{name: default.get(name) if value is None else value for name, value in own.items()})
