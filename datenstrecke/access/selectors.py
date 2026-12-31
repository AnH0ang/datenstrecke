from fnmatch import fnmatchcase
from typing import Any

from django.contrib.auth.models import Group
from django.db.models import Q, QuerySet

from datenstrecke.access.filters import AuditEntryFilter
from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, INSTANCE_SCOPES, Scope
from datenstrecke.authentication.models import Token
from datenstrecke.projects.models import PROD, Project
from datenstrecke.users.models import User
from datenstrecke.users.selectors import service_account_list, user_list


def binding_list_for(*, user: User, environment: str) -> QuerySet[RoleBinding]:
    """Bindings given to the user or to one of their groups. An empty environment stands for any."""
    bindings = RoleBinding.objects.filter(Q(user=user) | Q(group__in=user.groups.all())).select_related("role")
    if environment:
        kind = RoleBinding.Environments.PROD if environment == PROD else RoleBinding.Environments.DEV
        bindings = bindings.filter(environments__in=[RoleBinding.Environments.ALL, kind])
    return bindings


def scopes_held(*, user: User, project: str, environment: str) -> set[str]:
    """Scope patterns on the instance and on the project, for one environment."""
    bindings = binding_list_for(user=user, environment=environment)
    here = bindings.filter(Q(project=None) | Q(project__slug=project))
    return {scope for binding in here for scope in binding.role.scopes}


def scope_matches(*, scope: str, patterns: set[str] | list[str]) -> bool:
    return any(fnmatchcase(scope, pattern) for pattern in patterns)


def scope_granted(*, user: User, scope: str, project: str, environment: str, token: Token | None = None) -> bool:
    if token and (token.project.slug != project or not scope_matches(scope=scope, patterns=token.scopes)):
        return False
    if not user.is_active:
        return False
    # A scope that does not depend on the environment counts wherever the role is bound.
    where = environment if scope in ENVIRONMENT_SCOPES else ""
    return scope_matches(scope=scope, patterns=scopes_held(user=user, project=project, environment=where))


def scope_missing(
    *, actor: User, token: Token | None, scopes: list[str], project: Project | None, environments: str
) -> str:
    """The first of some scopes or patterns that somebody does not hold, or nothing.

    A pattern takes in every scope that it matches. So whoever holds it on branches only has it for `prod` no more than
    any of those scopes, and a token has it only where the token matches all of them as well.
    """
    slug = project.slug if project else ""
    limits = [] if token is None else [token.scopes if token.project.slug == slug else []]
    everywhere = scopes_held(user=actor, project=slug, environment="")
    kinds = {"all": ["prod", "dev"], "prod": ["prod"], "dev": ["dev"]}[environments]
    held = {kind: scopes_held(user=actor, project=slug, environment=kind) for kind in kinds}
    for scope in scopes:
        named = all(
            scope in patterns or scope_matches(scope=scope, patterns=patterns) for patterns in (everywhere, *limits)
        )
        if not named or not all(
            scope_matches(scope=known, patterns=patterns)
            for known in Scope
            if scope_matches(scope=known, patterns=[scope])
            for patterns in [*(held.values() if known in ENVIRONMENT_SCOPES else [everywhere]), *limits]
        ):
            return scope
    return ""


def instance_admin(*, user: User, token: Token | None = None) -> bool:
    """Whether somebody administers the instance. Nobody does with a token, because it belongs to one project."""
    return scope_granted(user=user, scope=Scope.INSTANCE_ADMIN, project="", environment="", token=token)


def account_exceeds(*, user: User, actor: User) -> bool:
    """Whether an account may do anything, in any project, that somebody else may not."""
    return any(
        scope_missing(
            actor=actor,
            token=None,
            scopes=binding.role.scopes,
            project=binding.project,
            environments=binding.environments,
        )
        for binding in binding_list_for(user=user, environment="").select_related("project")
    )


def scopes_effective(*, user: User, project: str, environment: str) -> list[str]:
    """Every single scope that the user has, with patterns written out."""
    everywhere = scopes_held(user=user, project=project, environment="")
    here = scopes_held(user=user, project=project, environment=environment)
    return [
        scope
        for scope in Scope
        if scope_matches(scope=scope, patterns=here if scope in ENVIRONMENT_SCOPES else everywhere)
    ]


def scope_list() -> list[dict[str, Any]]:
    """Every scope, and where it counts."""
    return [
        {
            "scope": scope.value,
            "description": scope.label,
            "per_environment": scope in ENVIRONMENT_SCOPES,
            "instance_only": scope in INSTANCE_SCOPES,
        }
        for scope in Scope
    ]


def scopes_by_kind(*, user: User, project: str) -> dict[str, list[str]]:
    """What a user may do in `prod`, and in every dev environment."""
    return {kind: scopes_effective(user=user, project=project, environment=kind) for kind in ("prod", "dev")}


def project_list_granted(
    *, user: User, scope: str, environment: str = "", token: Token | None = None
) -> QuerySet[Project]:
    """The projects for which `scope_granted` says yes. The bindings are read once for all of them."""
    projects = Project.objects.filter(id=token.project_id) if token else Project.objects.all()
    if not user.is_active or (token and not scope_matches(scope=scope, patterns=token.scopes)):
        return projects.none()
    where = environment if scope in ENVIRONMENT_SCOPES else ""
    bindings = binding_list_for(user=user, environment=where)
    held = {binding.project_id for binding in bindings if scope_matches(scope=scope, patterns=binding.role.scopes)}
    # A binding without a project is on the instance and counts in every project.
    return projects if None in held else projects.filter(id__in=held)


def project_list_readable(*, user: User, token: Token | None = None) -> QuerySet[Project]:
    return project_list_granted(user=user, scope=Scope.PROJECT_READ, token=token)


def role_list(*, instance: bool = False) -> list[Role]:
    """Roles that can be bound. Instance roles hold a scope that only exists there."""
    roles = Role.objects.exclude(name="trigger").order_by("-preset", "created_at")
    return [role for role in roles if instance or not role.instance]


def binding_list(*, project: Project | None) -> QuerySet[RoleBinding]:
    return (
        RoleBinding.objects.filter(project=project)
        .exclude(role__name="trigger")
        .select_related("role", "user", "group")
        .order_by("created_at")
    )


def group_list(*, project: Project | None, user: User, token: Token | None = None) -> QuerySet[Group]:
    """The groups that somebody may know of: all for an administrator of the instance, else those with a role here."""
    if instance_admin(user=user, token=token):
        return Group.objects.all()
    return Group.objects.filter(id__in=binding_list(project=project).values("group"))


def principal_list(*, project: Project | None, user: User, token: Token | None = None) -> list[dict[str, str]]:
    """Who can be picked for a role: people, groups and the service accounts of a project.

    Only an administrator of the instance sees everybody. Anybody else sees who has a role in the project already, or
    every project would give away who else has an account. They add others by e-mail address or by the name of a group.
    """
    people, groups = user_list(), group_list(project=project, user=user, token=token)
    if not instance_admin(user=user, token=token):
        people = people.filter(id__in=binding_list(project=project).values("user"))
    accounts = service_account_list(project=project) if project else []
    return [
        *({"id": str(one.id), "kind": one.kind, "name": one.label, "email": one.email} for one in people),
        *({"id": str(group.id), "kind": "group", "name": group.name, "email": ""} for group in groups),
        *({"id": str(one.id), "kind": one.kind, "name": one.label, "email": ""} for one in accounts),
    ]


def audit_list(*, project: str | None = None, filters: dict[str, Any] | None = None) -> QuerySet[AuditEntry]:
    entries = AuditEntry.objects.all() if project is None else AuditEntry.objects.filter(project=project)
    return AuditEntryFilter(filters or {}, entries).qs


def instance_admin_known(*, user: User) -> bool:
    """Whether somebody has the role of the administrator already, and not only through a group."""
    return user.bindings.filter(role__name="instance-admin", project=None).exists()
