"""Stops an organisation at its limits, before anything starts."""

from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.limits import limits_get
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.selectors.organizations import compute_hours_used, model_tokens_used, storage_used

GB = 1024**3


def limit_projects_check(*, organization: Organization) -> None:
    limit = limits_get(organization=organization).projects
    if limit is not None and organization.projects.count() >= limit:
        raise ApplicationError(
            _("{name} may have {limit} projects, and has them already"),
            code="limit_projects",
            values={"name": organization.name, "limit": limit},
        )


def limit_compute_check(*, organization: Organization) -> None:
    """Whether anything may still run this month."""
    limit = limits_get(organization=organization).compute_hours
    if limit is not None and compute_hours_used(organization=organization) >= limit:
        raise ApplicationError(
            _("{name} has used up its {limit} compute hours of this month"),
            code="limit_compute",
            values={"name": organization.name, "limit": limit},
        )


def limit_storage_check(*, organization: Organization, more: int = 0) -> None:
    """Whether there is room for something, in bytes. Snapshots count, and the file that is uploaded now."""
    limit = limits_get(organization=organization).storage_gb
    if limit is None:
        return
    if storage_used(organization=organization) + more >= limit * GB:
        raise ApplicationError(
            _("{name} has used up its {limit} GB of storage. Delete a project or keep fewer snapshots"),
            code="limit_storage",
            values={"name": organization.name, "limit": limit},
        )


def limit_tokens_check(*, organization: Organization) -> None:
    limit = limits_get(organization=organization).model_tokens
    if limit is not None and model_tokens_used(organization=organization) >= limit:
        raise ApplicationError(
            _("{name} has used up its {limit} tokens of this month. A model with a key of your own still works"),
            code="limit_tokens",
            values={"name": organization.name, "limit": limit},
        )
