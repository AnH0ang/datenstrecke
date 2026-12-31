import re
import secrets
from collections.abc import Mapping
from typing import Any

import structlog
from django.db import transaction
from django.utils.text import slugify
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.services import binding_delete, organization_role_ensure
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.limits import LIMITS
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.runs.services.triggers import trigger_sync
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@transaction.atomic
def organization_create(*, slug: str, name: str, actor: User) -> Organization:
    organization = Organization(slug=slug, name=name, created_by=actor)
    organization.full_clean()
    organization.save()
    logger.info("organization created", organization=slug, user=str(actor.id))
    return organization


@transaction.atomic
def organization_own_ensure(*, user: User) -> Organization:
    """The organisation of somebody who has signed up. Its name can be changed later."""
    found = Organization.objects.filter(created_by=user).order_by("created_at").first()
    if found:
        return found
    # The part before the @ says nothing about others, and the letters behind it keep it apart from theirs.
    base = re.sub(r"^[^a-z]+", "", slugify(user.email.partition("@")[0]))[:40] or "team"
    organization = organization_create(slug=f"{base}-{secrets.token_hex(3)}", name=user.label[:100], actor=user)
    organization_role_ensure(user=user, organization=organization, role="organization-admin")
    return organization


@transaction.atomic
def organization_update(*, organization: Organization, data: Mapping[str, Any]) -> Organization:
    return model_update(instance=organization, fields=["name"], data=data)[0]


@transaction.atomic
def organization_limits_set(*, organization: Organization, data: Mapping[str, Any]) -> Organization:
    """What the operator allows an organisation. None goes back to the limit of the installation."""
    values = {f"max_{name}" if name in LIMITS else name: value for name, value in data.items()}
    updated, _changed = model_update(
        instance=organization, fields=[*(f"max_{name}" for name in LIMITS), "pools"], data=values
    )
    logger.info("limits changed", organization=organization.slug, **data)
    return updated


@transaction.atomic
def organization_delete(*, organization: Organization) -> None:
    """Delete one that has nothing left. What it has used stays on record."""
    if organization.projects.exists():
        raise ApplicationError(_("Delete or move the projects of the organization first"), code="has_projects")
    if Organization.objects.count() == 1:
        raise ApplicationError(_("This is the only organization"), code="last_organization")
    slug = organization.slug
    organization.delete()
    logger.info("organization deleted", organization=slug)


@transaction.atomic
def organization_member_delete(*, binding: RoleBinding) -> None:
    """Take a role in an organisation away. The last person who can give roles stays."""
    others = RoleBinding.objects.filter(organization=binding.organization).exclude(id=binding.id).select_related("role")
    if Scope.ORGANIZATION_UPDATE in binding.role.scopes and not any(
        Scope.ORGANIZATION_UPDATE in other.role.scopes for other in others
    ):
        raise ApplicationError(_("This is the last administrator of the organization"), code="last_admin")
    binding_delete(binding=binding)


@transaction.atomic
def project_move(*, project: Project, organization: Organization) -> Project:
    """Bring a project into another organisation. Its members keep their roles in it, and what it shared with its old
    neighbours ends."""
    before = project.organization.slug
    model_update(instance=project, fields=["organization"], data={"organization": organization})
    transaction.on_commit(lambda: trigger_sync(project=project))
    logger.info("project moved", project=project.slug, source=before, organization=organization.slug)
    return project
