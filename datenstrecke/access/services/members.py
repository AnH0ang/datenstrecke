from django.contrib.auth.models import Group
from django.db import transaction

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.selectors.principals import group_list
from datenstrecke.access.services.bindings import binding_set
from datenstrecke.authentication.models import Token
from datenstrecke.common.utils import email_normalize, get_object
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import group_ensure, user_create


@transaction.atomic
def principal_ensure(
    *,
    kind: str,
    principal: str,
    project: Project | None,
    actor: User,
    token: Token | None = None,
    organization: Organization | None = None,
) -> tuple[User | None, Group | None]:
    """An existing principal, or a person or group that has not signed in yet. One of the two is None.

    The ids of groups count up. So an id of a group that the actor may not know of is as good as one that does not
    exist, or the answer would tell its name.
    """
    if kind == "group":
        if principal.isdigit():
            known = group_list(project=project, user=actor, token=token, organization=organization)
            return None, get_object(known, id=principal)
        return None, group_ensure(name=principal)
    if "@" in principal:
        found = User.objects.filter(email=email_normalize(principal), kind=User.Kind.PERSON).first()
        return found or user_create(email=principal), None
    if kind == User.Kind.SERVICE:
        return get_object(User, id=principal, kind=kind, project=project), None
    return get_object(User, id=principal, kind=kind), None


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
    user, group = principal_ensure(
        kind=kind, principal=principal, project=project, actor=actor, token=token, organization=organization
    )
    return binding_set(
        role=role,
        project=project,
        organization=organization,
        environments=environments,
        actor=actor,
        token=token,
        user=user,
        group=group,
    )
