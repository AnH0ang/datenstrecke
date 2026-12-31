from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Any

from django.contrib.auth.models import Group
from django.db.models import Q, QuerySet

from datenstrecke.access.filters import AuditEntryFilter
from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, INSTANCE_SCOPES, Scope
from datenstrecke.authentication.models import Token
from datenstrecke.common.utils import get_object
from datenstrecke.organizations.models import Organization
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


def scopes_held(*, user: User, project: str, environment: str, organization: str = "") -> set[str]:
    """Scope patterns on the instance, on the organisation and on the project, for one environment.

    A project says itself which organisation it belongs to, so only one of both is named.
    """
    bindings = binding_list_for(user=user, environment=environment)
    here = Q(project=None, organization=None)
    if project:
        owner = Project.objects.filter(slug=project).values("organization")
        here |= Q(project__slug=project) | Q(organization__in=owner)
    if organization:
        here |= Q(organization__slug=organization)
    return {scope for binding in bindings.filter(here) for scope in binding.role.scopes}


def scope_matches(*, scope: str, patterns: set[str] | list[str]) -> bool:
    return any(fnmatchcase(scope, pattern) for pattern in patterns)


def scope_granted(
    *, user: User, scope: str, project: str, environment: str, token: Token | None = None, organization: str = ""
) -> bool:
    if token and (token.project.slug != project or not scope_matches(scope=scope, patterns=token.scopes)):
        return False
    if not user.is_active:
        return False
    # A scope that does not depend on the environment counts wherever the role is bound.
    where = environment if scope in ENVIRONMENT_SCOPES else ""
    held = scopes_held(user=user, project=project, environment=where, organization=organization)
    return scope_matches(scope=scope, patterns=held)


def scope_missing(
    *,
    actor: User,
    token: Token | None,
    scopes: list[str],
    project: Project | None,
    environments: str,
    organization: Organization | None = None,
) -> str:
    """The first of some scopes or patterns that somebody does not hold, or nothing.

    A pattern takes in every scope that it matches. So whoever holds it on branches only has it for `prod` no more than
    any of those scopes, and a token has it only where the token matches all of them as well.
    """
    slug, owner = project.slug if project else "", organization.slug if organization else ""
    limits = [] if token is None else [token.scopes if token.project.slug == slug else []]
    everywhere = scopes_held(user=actor, project=slug, environment="", organization=owner)
    kinds = {"all": ["prod", "dev"], "prod": ["prod"], "dev": ["dev"]}[environments]
    held = {kind: scopes_held(user=actor, project=slug, environment=kind, organization=owner) for kind in kinds}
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
            organization=binding.organization,
            environments=binding.environments,
        )
        for binding in binding_list_for(user=user, environment="").select_related("project", "organization")
    )


def scopes_effective(*, user: User, project: str, environment: str, organization: str = "") -> list[str]:
    """Every single scope that the user has, with patterns written out."""
    everywhere = scopes_held(user=user, project=project, environment="", organization=organization)
    here = scopes_held(user=user, project=project, environment=environment, organization=organization)
    return [
        scope
        for scope in Scope
        if scope_matches(scope=scope, patterns=here if scope in ENVIRONMENT_SCOPES else everywhere)
    ]


def scopes_outside(*, user: User) -> list[str]:
    """What somebody may do on the instance, and whether there is an organisation that they may create projects in."""
    held = scopes_effective(user=user, project="", environment="")
    create = Scope.PROJECT_CREATE
    if create not in held and organization_list_granted(user=user, scope=create).exists():
        held.append(create)
    return held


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
    held = {
        (binding.organization_id, binding.project_id)
        for binding in bindings
        if scope_matches(scope=scope, patterns=binding.role.scopes)
    }
    # One without both is on the instance and counts in every project.
    if (None, None) in held:
        return projects
    organizations, single = {owner for owner, _ in held if owner}, {project for _, project in held if project}
    return projects.filter(Q(id__in=single) | Q(organization__in=organizations))


def organization_list_granted(*, user: User, scope: str, token: Token | None = None) -> QuerySet[Organization]:
    """The organisations in which somebody holds a scope. A token holds none, because it belongs to one project."""
    if not user.is_active or token:
        return Organization.objects.none()
    bindings = binding_list_for(user=user, environment="").filter(project=None)
    held = {item.organization_id for item in bindings if scope_matches(scope=scope, patterns=item.role.scopes)}
    found = Organization.objects.order_by("created_at")
    return found if None in held else found.filter(id__in=held)


def organization_creatable(*, user: User, token: Token | None, slug: str = "") -> Organization | None:
    """Where somebody creates a project: in the organisation they name, or in the first one that lets them."""
    open_to = organization_list_granted(user=user, scope=Scope.PROJECT_CREATE, token=token)
    return (open_to.filter(slug=slug) if slug else open_to).first()


def project_list_readable(*, user: User, token: Token | None = None) -> QuerySet[Project]:
    return project_list_granted(user=user, scope=Scope.PROJECT_READ, token=token)


def role_list(*, level: str = "project") -> list[Role]:
    """The roles that can be given in a project, in an organisation or on the instance. A larger place has those of the
    smaller ones as well."""
    levels = ("project", "organization", "instance")
    allowed = levels[: levels.index(level) + 1]
    return [
        role for role in Role.objects.exclude(name="trigger").order_by("-preset", "created_at") if role.level in allowed
    ]


def binding_list(*, project: Project | None, organization: Organization | None = None) -> QuerySet[RoleBinding]:
    """The roles that were given in one place. Without a project and an organisation, that is the instance."""
    return (
        RoleBinding.objects.filter(project=project, organization=organization)
        .exclude(role__name="trigger")
        .select_related("role", "user", "group")
        .order_by("created_at")
    )


def binding_list_known(
    *, project: Project | None, organization: Organization | None, user: User, token: Token | None = None
) -> QuerySet[RoleBinding]:
    """The bindings whose people and groups somebody may know of: those of a project, and those of its organisation if
    the person belongs to that one."""
    here = binding_list(project=project, organization=organization)
    owner = project.organization if project else organization
    if owner is None or not scope_granted(
        user=user, scope=Scope.ORGANIZATION_READ, project="", environment="", token=token, organization=owner.slug
    ):
        return here
    return here | binding_list(project=None, organization=owner)


@dataclass(frozen=True)
class Colleague:
    """Somebody who can be asked for something in a project, and whether they could do it."""

    user: User
    can_publish: bool
    can_see_runs: bool
    """In `prod`."""


def colleague_list(*, project: Project, user: User, token: Token | None = None) -> list[Colleague]:
    """The people with a role in a project, also through a group. Whoever has never signed in is left out."""
    known = binding_list_known(project=project, organization=None, user=user, token=token)
    people = user_list().filter(Q(id__in=known.values("user")) | Q(groups__in=known.values("group"))).distinct()
    # Every role that counts here, read once for all of them.
    owner = Q(project=None, organization=project.organization) | Q(project=None, organization=None)
    bindings = [*RoleBinding.objects.filter(Q(project=project) | owner).select_related("role")]
    found = []
    for person in people.prefetch_related("groups"):
        if person.pending:
            continue
        groups = {group.pk for group in person.groups.all()}
        own = [item for item in bindings if item.user_id == person.id or item.group_id in groups]
        prod = [item for item in own if item.environments != RoleBinding.Environments.DEV]
        found.append(
            Colleague(
                user=person,
                can_publish=any(scope_matches(scope=Scope.FLOW_PUBLISH, patterns=item.role.scopes) for item in own),
                can_see_runs=any(scope_matches(scope=Scope.RUN_READ, patterns=item.role.scopes) for item in prod),
            )
        )
    return found


def group_list(
    *,
    project: Project | None,
    user: User,
    token: Token | None = None,
    organization: Organization | None = None,
) -> QuerySet[Group]:
    """The groups that somebody may know of: all for an administrator of the instance, else those with a role here."""
    if instance_admin(user=user, token=token):
        return Group.objects.all()
    known = binding_list_known(project=project, organization=organization, user=user, token=token)
    return Group.objects.filter(id__in=known.values("group"))


def principal_list(
    *,
    project: Project | None,
    user: User,
    token: Token | None = None,
    organization: Organization | None = None,
) -> list[dict[str, str]]:
    """Who can be picked for a role: people, groups and the service accounts of a project.

    Only an administrator of the instance sees everybody. Anybody else sees who has a role in the project already, and
    their colleagues in the same organisation. Otherwise every project would give away who else has an account. They add
    others by e-mail address or by the name of a group.
    """
    people = user_list()
    groups = group_list(project=project, user=user, token=token, organization=organization)
    if not instance_admin(user=user, token=token):
        known = binding_list_known(project=project, organization=organization, user=user, token=token)
        people = people.filter(id__in=known.values("user"))
    accounts = service_account_list(project=project) if project else []
    return [
        *({"id": str(one.id), "kind": one.kind, "name": one.label, "email": one.email} for one in people),
        *({"id": str(group.id), "kind": "group", "name": group.name, "email": ""} for group in groups),
        *({"id": str(one.id), "kind": one.kind, "name": one.label, "email": ""} for one in accounts),
    ]


def audit_list(*, project: str | None = None, filters: dict[str, Any] | None = None) -> QuerySet[AuditEntry]:
    """The log of the instance, or of one project. Whoever has its name now does not see what an earlier one did."""
    entries = AuditEntry.objects.all()
    if project is not None:
        found = get_object(Project, slug=project)
        # Entries from before had only the name.
        entries = entries.filter(
            Q(project_key=found.id.hex) | Q(project=project, project_key="", created_at__gte=found.created_at)
        )
    return AuditEntryFilter(filters or {}, entries).qs


def instance_admin_known(*, user: User) -> bool:
    """Whether somebody has the role of the administrator already, and not only through a group."""
    return user.bindings.filter(role__name="instance-admin", project=None, organization=None).exists()
