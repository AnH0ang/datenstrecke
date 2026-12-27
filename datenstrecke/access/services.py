from typing import Any

import structlog
from django.contrib.auth.models import Group
from django.db import transaction
from django.shortcuts import get_object_or_404

from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, PRESET_ROLES, Scope
from datenstrecke.access.selectors import scope_matches, scopes_held
from datenstrecke.authentication.selectors import sign_up_open
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create

logger = structlog.get_logger(__name__)


def audit_record(
    *,
    actor: User,
    operation: str,
    outcome: str = "allowed",
    token: Any = None,
    scope: str = "",
    project: str = "",
    environment: str = "",
    target: str = "",
    request_id: str = "",
) -> AuditEntry:
    return AuditEntry.objects.create(
        principal=actor.email or actor.username,
        token=token.name if token else "",
        operation=operation,
        scope=scope,
        project=project,
        environment=environment[:128],
        target=target[:300],
        outcome=outcome,
        request_id=request_id[:64],
    )


@transaction.atomic
def roles_setup() -> None:
    """Write the preset roles as this version defines them."""
    for name, (description, scopes) in PRESET_ROLES.items():
        values = {"description": description, "scopes": [str(scope) for scope in scopes], "preset": True}
        Role.objects.update_or_create(name=name, defaults=values)


def grant_check(*, actor: User, scopes: list[str], project: Project | None, environments: str) -> None:
    """A caller can grant only scopes the caller holds."""
    slug = project.slug if project else ""
    kinds = {"all": ["prod", "dev"], "prod": ["prod"], "dev": ["dev"]}[environments]
    everywhere = scopes_held(user=actor, project=slug, environment="")
    for kind in kinds:
        held = scopes_held(user=actor, project=slug, environment=kind)
        for scope in scopes:
            if scope not in held and not scope_matches(scope, held if scope in ENVIRONMENT_SCOPES else everywhere):
                raise ApplicationError(f"You do not hold {scope}, so you cannot grant it", code="grant_ceiling")


@transaction.atomic
def principal_ensure(*, kind: str, principal: str, project: Project | None) -> dict[str, Any]:
    """An existing principal, or a person or group that has not signed in yet, as an argument of `binding_set`."""
    if kind == "group":
        if principal.isdigit():
            return {"group": get_object_or_404(Group, id=principal)}
        return {"group": Group.objects.get_or_create(name=principal)[0]}
    if "@" in principal:
        found = User.objects.filter(email=principal.lower(), kind=User.Kind.PERSON).first()
        if found is None and sign_up_open():
            # An account without a password would only keep this person from signing up.
            raise ApplicationError(f"{principal} has no account. Ask them to sign up first", code="unknown_person")
        return {"user": found or user_create(email=principal)}
    owner = {"project": project} if kind == "service" else {}
    return {"user": get_object_or_404(User, id=principal, kind=kind, **owner)}


@transaction.atomic
def binding_set(
    *,
    role: Role,
    project: Project | None,
    environments: str,
    actor: User | None,
    user: User | None = None,
    group: Group | None = None,
) -> RoleBinding:
    if actor:
        grant_check(actor=actor, scopes=role.scopes, project=project, environments=environments)
    if user and user.project_id and (project is None or user.project_id != project.id):
        raise ApplicationError("A service account belongs to one project")
    existing = RoleBinding.objects.filter(
        role=role, user=user, group=group, project=project, environments=environments
    ).first()
    if existing:
        return existing
    binding = RoleBinding(role=role, user=user, group=group, project=project, environments=environments)
    binding.full_clean()
    binding.save()
    logger.info(
        "role granted",
        role=role.name,
        user=str(user.id) if user else None,
        group=group.name if group else None,
        project=project.slug if project else None,
        environments=environments,
    )
    return binding


@transaction.atomic
def binding_delete(*, binding: RoleBinding) -> None:
    if scope_matches(Scope.INSTANCE_ADMIN, binding.role.scopes) and binding.project is None:
        others = [
            other
            for other in RoleBinding.objects.filter(project=None).exclude(id=binding.id).select_related("role")
            if scope_matches(Scope.INSTANCE_ADMIN, other.role.scopes)
        ]
        if not others:
            raise ApplicationError("This is the last instance administrator", code="last_admin")
    binding.delete()
    logger.info(
        "role revoked",
        role=binding.role.name,
        user=str(binding.user_id) if binding.user_id else None,
        group=binding.group.name if binding.group else None,
        project=binding.project.slug if binding.project else None,
        environments=binding.environments,
    )


def scopes_check(scopes: list[str]) -> None:
    unknown = [scope for scope in scopes if not any(scope_matches(known, [scope]) for known in Scope)]
    if unknown:
        raise ApplicationError(f"Unknown scope {unknown[0]}", code="unknown_scope")


@transaction.atomic
def role_set(*, actor: User, name: str, description: str, scopes: list[str], role: Role | None = None) -> Role:
    scopes_check(scopes)
    grant_check(actor=actor, scopes=scopes, project=None, environments="all")
    if role and role.preset:
        raise ApplicationError("Preset roles cannot be edited", code="preset_role")
    role = role or Role()
    role.name, role.description, role.scopes = name, description, scopes
    role.full_clean()
    role.save()
    return role


@transaction.atomic
def role_delete(*, role: Role) -> None:
    if role.preset:
        raise ApplicationError("Preset roles cannot be deleted", code="preset_role")
    if role.bindings.exists():
        raise ApplicationError("The role is still in use. Remove its bindings first", code="role_in_use")
    role.delete()


def instance_admin_ensure(*, user: User) -> None:
    role = Role.objects.get(name="instance-admin")
    binding_set(role=role, project=None, environments="all", actor=None, user=user)
