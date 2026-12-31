from collections.abc import Iterable
from typing import Any

import structlog
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import Group
from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.scopes import PRESET_ROLES, Scope
from datenstrecke.access.selectors import group_list, instance_admin_known, scope_matches, scope_missing
from datenstrecke.authentication.models import SecondFactor, Token
from datenstrecke.common.utils import email_normalize, get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import group_ensure, user_create, user_password_set

logger = structlog.get_logger(__name__)


def audit_record(
    *,
    actor: User,
    operation: str,
    outcome: str = AuditEntry.Outcome.ALLOWED,
    token: Any = None,
    scope: str = "",
    project: str = "",
    organization: str = "",
    environment: str = "",
    target: str = "",
    request_id: str = "",
) -> AuditEntry:
    """What a request names can be anything, so it is cut to what fits. A long name must not fail the request."""
    owner = Project.objects.filter(slug=project).values_list("id", "organization__slug").first() if project else None
    entry = AuditEntry(
        principal=actor.email or actor.username,
        token=token.name if token else "",
        operation=operation,
        scope=scope,
        project=project[:64],
        project_key=owner[0].hex if owner else "",
        organization=owner[1] if owner else organization[:48],
        environment=environment[:128],
        target=target[:300],
        outcome=outcome,
        request_id=request_id[:64],
    )
    entry.full_clean()
    entry.save()
    return entry


@transaction.atomic
def roles_setup() -> None:
    """Write the preset roles as this version defines them."""
    for name, (description, scopes) in PRESET_ROLES.items():
        values = {"description": description, "scopes": scopes, "preset": True}
        Role.objects.update_or_create(name=name, defaults=values)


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
def principal_ensure(
    *,
    kind: str,
    principal: str,
    project: Project | None,
    actor: User,
    token: Token | None = None,
    organization: Organization | None = None,
) -> dict[str, Any]:
    """An existing principal, or a person or group that has not signed in yet, as an argument of `binding_set`.

    The ids of groups count up. So an id of a group that the actor may not know of is as good as one that does not
    exist, or the answer would tell its name.
    """
    if kind == "group":
        if principal.isdigit():
            known = group_list(project=project, user=actor, token=token, organization=organization)
            return {"group": get_object(known, id=principal)}
        return {"group": group_ensure(name=principal)}
    if "@" in principal:
        found = User.objects.filter(email=email_normalize(principal), kind=User.Kind.PERSON).first()
        return {"user": found or user_create(email=principal)}
    owner = {"project": project} if kind == User.Kind.SERVICE else {}
    return {"user": get_object(User, id=principal, kind=kind, **owner)}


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
def member_create(
    *,
    project: Project | None,
    kind: str,
    principal: str,
    role: Role,
    environments: str,
    actor: User,
    token: Token | None = None,
    organization: Organization | None = None,
) -> RoleBinding:
    """Give a role to somebody. When the role is refused, no account or group is left behind."""
    who = principal_ensure(
        kind=kind, principal=principal, project=project, actor=actor, token=token, organization=organization
    )
    return binding_set(
        role=role,
        project=project,
        organization=organization,
        environments=environments,
        actor=actor,
        token=token,
        **who,
    )


@transaction.atomic
def binding_delete(*, binding: RoleBinding) -> None:
    everywhere = binding.project is None and binding.organization is None
    if everywhere and scope_matches(scope=Scope.INSTANCE_ADMIN, patterns=binding.role.scopes):
        elsewhere = RoleBinding.objects.filter(project=None, organization=None).exclude(id=binding.id)
        others = [
            other
            for other in elsewhere.select_related("role")
            if scope_matches(scope=Scope.INSTANCE_ADMIN, patterns=other.role.scopes)
        ]
        if not others:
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


@transaction.atomic
def access_revoke(*, user: User, accounts: Iterable[SocialAccount]) -> None:
    """The owner of an account has come, and somebody else may have had it before. The tokens end, and these provider
    accounts do not open it any more. Passwords and sessions are for the caller."""
    tokens, providers = [token.name for token in user.tokens.all()], [account.provider for account in accounts]
    user.tokens.all().delete()
    SocialAccount.objects.filter(id__in=[account.pk for account in accounts]).delete()
    ended = {"tokens": tokens, "accounts at": providers}
    target = "; ".join(f"{what} {', '.join(names)}" for what, names in ended.items() if names)
    audit_record(actor=user, operation="access_revoke", target=target)
    logger.warning("access of somebody else ended", user=str(user.id), tokens=tokens, providers=providers)


def instance_admin_ensure(*, user: User) -> None:
    role = Role.objects.get(name="instance-admin")
    binding_set(role=role, project=None, environments=RoleBinding.Environments.ALL, actor=None, user=user)


def organization_role_ensure(*, user: User, organization: Organization, role: str) -> None:
    everywhere = RoleBinding.Environments.ALL
    found = Role.objects.get(name=role)
    binding_set(role=found, project=None, organization=organization, environments=everywhere, actor=None, user=user)


@transaction.atomic
def instance_admin_setup(*, email: str, password: str) -> User:
    """The administrator that the operator configured. Only a password that they have chosen since then wins over the
    configured one."""
    user = User.objects.filter(email=email_normalize(email)).first() or user_create(email=email, password=password)
    known = instance_admin_known(user=user)
    if not (known and user.password_changed_at) and not user.check_password(password):
        # Somebody else may have signed up with the address. This ends their sessions as well.
        user_password_set(user=user, password=password)
    if not known:
        # Or they came through a provider, or turned on a second factor of their own. The administrator can come through
        # the provider again, if it has checked the address.
        SecondFactor.objects.filter(user=user).delete()
        accounts = SocialAccount.objects.filter(user=user)
        if accounts or user.tokens.exists():
            access_revoke(user=user, accounts=accounts)
    instance_admin_ensure(user=user)
    return user
