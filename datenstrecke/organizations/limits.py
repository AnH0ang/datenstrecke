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
    """What counts for one organisation: its own limit, or else the one of the installation."""
    usual = limits_default()
    return OrganizationLimits(
        projects=own_or_usual(organization.max_projects, usual.get("projects")),
        steps=own_or_usual(organization.max_steps, usual.get("steps")),
        notebooks=own_or_usual(organization.max_notebooks, usual.get("notebooks")),
        memory_gb=own_or_usual(organization.max_memory_gb, usual.get("memory_gb")),
        cpus=own_or_usual(organization.max_cpus, usual.get("cpus")),
        step_minutes=own_or_usual(organization.max_step_minutes, usual.get("step_minutes")),
        storage_gb=own_or_usual(organization.max_storage_gb, usual.get("storage_gb")),
        compute_hours=own_or_usual(organization.max_compute_hours, usual.get("compute_hours")),
        model_tokens=own_or_usual(organization.max_model_tokens, usual.get("model_tokens")),
    )


def own_or_usual(own: float | None, usual: float | None) -> Any:
    """Zero is a limit as well."""
    return usual if own is None else own
