"""Where somebody may do something: the projects and the organisations in which they hold a scope."""

from django.db.models import Q, QuerySet

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, Scope, scope_matches
from datenstrecke.access.selectors.bindings import binding_list_for
from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.authentication.models import Token
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def scopes_outside(*, user: User) -> list[str]:
    """What somebody may do on the instance, and whether there is an organisation that they may create projects in."""
    held = scopes_effective(user=user, project="", environment="")
    create = Scope.PROJECT_CREATE
    if create not in held and organization_list_granted(user=user, scope=create).exists():
        held.append(create)
    return held


def project_list_granted(
    *, user: User, scope: str, environment: str = "", token: Token | None = None
) -> QuerySet[Project]:
    """The projects for which `scope_granted` says yes. The bindings are read once for all of them."""
    projects = Project.objects.filter(id=token.project_id) if token else Project.objects.all()
    if not user.is_active or (token and not scope_matches(scope=scope, patterns=token.scopes)):
        return projects.none()
    where = environment if scope in ENVIRONMENT_SCOPES else ""
    bindings = binding_list_for(user=user, environment=where)
    held = {(binding.organization_id, binding.project_id) for binding in bindings if binding.role.grants(scope)}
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
    held = {item.organization_id for item in bindings if item.role.grants(scope)}
    found = Organization.objects.order_by("created_at")
    return found if None in held else found.filter(id__in=held)


def organization_creatable(*, user: User, token: Token | None, slug: str = "") -> Organization | None:
    """Where somebody creates a project: in the organisation they name, or in the first one that lets them."""
    open_to = organization_list_granted(user=user, scope=Scope.PROJECT_CREATE, token=token)
    return (open_to.filter(slug=slug) if slug else open_to).first()


def project_list_readable(*, user: User, token: Token | None = None) -> QuerySet[Project]:
    return project_list_granted(user=user, scope=Scope.PROJECT_READ, token=token)
