import structlog
from django.contrib.auth.models import Group
from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_missing
from datenstrecke.authentication.models import Token
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def grant_check(
    *,
    actor: User,
    token: Token | None,
    scopes: list[str],
    project: Project | None,
    environments: str,
    organization: Organization | None = None,
) -> None:
    """Nobody can grant more than they hold themselves. Whoever comes with a token holds what the token does."""
    if missing := scope_missing(
        actor=actor,
        token=token,
        scopes=scopes,
        project=project,
        organization=organization,
        environments=environments,
    ):
        raise ApplicationError(
            _("You do not hold {scope}, so you cannot grant it"), code="grant_ceiling", values={"scope": missing}
        )


@transaction.atomic
def binding_set(
    *,
    role: Role,
    project: Project | None,
    environments: str,
    actor: User | None,
    token: Token | None = None,
    user: User | None = None,
    group: Group | None = None,
    organization: Organization | None = None,
) -> RoleBinding:
    if role.instance and (project or organization):
        raise ApplicationError(_("{name} is a role of the instance"), code="instance_role", values={"name": role.name})
    if project and role.level == "organization":
        raise ApplicationError(
            _("{name} is a role of an organization"), code="organization_role", values={"name": role.name}
        )
    if actor:
        grant_check(
            actor=actor,
            token=token,
            scopes=role.scopes,
            project=project,
            organization=organization,
            environments=environments,
        )
    if user and user.project_id and (project is None or user.project_id != project.id):
        raise ApplicationError(_("A service account belongs to one project"))
    existing = RoleBinding.objects.filter(
        role=role, user=user, group=group, project=project, organization=organization, environments=environments
    ).first()
    if existing:
        return existing
    binding = RoleBinding(
        role=role, user=user, group=group, project=project, organization=organization, environments=environments
    )
    binding.full_clean()
    binding.save()
    logger.info(
        "role granted",
        role=role.name,
        user=str(user.id) if user else None,
        group=group.name if group else None,
        project=project.slug if project else None,
        organization=organization.slug if organization else None,
        environments=environments,
    )
    return binding


@transaction.atomic
def binding_delete(*, binding: RoleBinding) -> None:
    everywhere = binding.project is None and binding.organization is None
    if everywhere and binding.role.grants(Scope.INSTANCE_ADMIN):
        others = RoleBinding.objects.filter(project=None, organization=None).exclude(id=binding.id)
        if not any(other.role.grants(Scope.INSTANCE_ADMIN) for other in others.select_related("role")):
            raise ApplicationError(_("This is the last instance administrator"), code="last_admin")
    binding.delete()
    logger.info(
        "role revoked",
        role=binding.role.name,
        user=str(binding.user_id) if binding.user_id else None,
        group=binding.group.name if binding.group else None,
        project=binding.project.slug if binding.project else None,
        organization=binding.organization.slug if binding.organization else None,
        environments=binding.environments,
    )
    if binding.user and binding.user.pending and not binding.user.bindings.exists():
        # Nobody has ever used this account. Left behind, it would only keep its person from signing up.
        binding.user.delete()


def organization_role_ensure(*, user: User, organization: Organization, role: str) -> None:
    everywhere = RoleBinding.Environments.ALL
    found = Role.objects.get(name=role)
    binding_set(role=found, project=None, organization=organization, environments=everywhere, actor=None, user=user)
