from django.contrib.auth.models import Group
from django.db.models import QuerySet

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.bindings import binding_list
from datenstrecke.access.selectors.scopes import instance_admin, scope_granted
from datenstrecke.authentication.models import Token
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.selectors import service_account_list, user_list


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
