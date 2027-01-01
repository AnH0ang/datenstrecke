from django.db.models import Q, QuerySet

from datenstrecke.access.models import RoleBinding
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import PROD, Project
from datenstrecke.users.models import User


def binding_list_for(*, user: User, environment: str) -> QuerySet[RoleBinding]:
    """Bindings given to the user or to one of their groups. An empty environment stands for any."""
    bindings = RoleBinding.objects.filter(Q(user=user) | Q(group__in=user.groups.all())).select_related("role")
    if environment:
        kind = RoleBinding.Environments.PROD if environment == PROD else RoleBinding.Environments.DEV
        bindings = bindings.filter(environments__in=[RoleBinding.Environments.ALL, kind])
    return bindings


def binding_list(*, project: Project | None, organization: Organization | None = None) -> QuerySet[RoleBinding]:
    """The roles that were given in one place. Without a project and an organisation, that is the instance."""
    return (
        RoleBinding.objects.filter(project=project, organization=organization)
        .exclude(role__name="trigger")
        .select_related("role", "user", "group")
        .order_by("created_at")
    )


def instance_admin_known(*, user: User) -> bool:
    """Whether somebody has the role of the administrator already, and not only through a group."""
    return user.bindings.filter(role__name="instance-admin", project=None, organization=None).exists()
