from dataclasses import dataclass

from django.db.models import Q

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.principals import binding_list_known
from datenstrecke.authentication.models import Token
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.selectors import user_list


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
                can_publish=any(item.role.grants(Scope.FLOW_PUBLISH) for item in own),
                can_see_runs=any(item.role.grants(Scope.RUN_READ) for item in prod),
            )
        )
    return found
