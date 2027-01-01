from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.scopes import PRESET_ROLES, Scope, scope_matches
from datenstrecke.access.services.bindings import grant_check
from datenstrecke.authentication.models import Token
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User


@transaction.atomic
def roles_setup() -> None:
    """Write the preset roles as this version defines them."""
    for name, (description, scopes) in PRESET_ROLES.items():
        values = {"description": description, "scopes": scopes, "preset": True}
        Role.objects.update_or_create(name=name, defaults=values)


def scopes_check(scopes: list[str]) -> None:
    unknown = [scope for scope in scopes if not any(scope_matches(scope=known, patterns=[scope]) for known in Scope)]
    if unknown:
        raise ApplicationError(_("Unknown scope {value}"), code="unknown_scope", values={"value": unknown[0]})


@transaction.atomic
def role_set(
    *,
    actor: User,
    name: str,
    description: str,
    scopes: list[str],
    role: Role | None = None,
    token: Token | None = None,
) -> Role:
    scopes_check(scopes)
    grant_check(actor=actor, token=token, scopes=scopes, project=None, environments=RoleBinding.Environments.ALL)
    if role and role.preset:
        raise ApplicationError(_("Preset roles cannot be edited"), code="preset_role")
    role = role or Role()
    role.name, role.description, role.scopes = name, description, scopes
    role.full_clean()
    role.save()
    return role


@transaction.atomic
def role_delete(*, role: Role) -> None:
    if role.preset:
        raise ApplicationError(_("Preset roles cannot be deleted"), code="preset_role")
    if role.bindings.exists():
        raise ApplicationError(_("The role is still in use. Remove its bindings first"), code="role_in_use")
    role.delete()
