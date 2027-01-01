from typing import Any

from django.db.models import Q

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, INSTANCE_SCOPES, Scope, scope_matches
from datenstrecke.access.selectors.bindings import binding_list_for
from datenstrecke.authentication.models import Token
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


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
