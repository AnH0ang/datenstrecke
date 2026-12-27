import pytest

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.services import binding_set, role_set
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import service_account_create
from datenstrecke.users.tests.factories import UserFactory


def test_a_caller_grants_only_what_the_caller_holds(shop):
    lead = UserFactory()
    role = role_set(
        actor=RoleBinding.objects.first().user, name="lead", description="", scopes=["member:write", "flow:read"]
    )
    BindingFactory(user=lead, role=role, project=shop)
    viewer, admin = Role.objects.get(name="viewer"), Role.objects.get(name="admin")
    with pytest.raises(ApplicationError, match="so you cannot grant it"):
        binding_set(role=admin, project=shop, environments="all", actor=lead, user=lead)
    with pytest.raises(ApplicationError):
        binding_set(role=viewer, project=shop, environments="all", actor=lead, user=lead)


def test_a_role_of_the_instance_stays_off_projects(shop, owner):
    role = Role.objects.get(name="project-creator")
    with pytest.raises(ApplicationError, match="is a role of the instance"):
        binding_set(role=role, project=shop, environments="all", actor=owner, user=UserFactory())
    assert binding_set(role=role, project=None, environments="all", actor=owner, user=UserFactory()).project is None


def test_a_service_account_stays_in_its_project(shop, owner):
    account = service_account_create(project=ProjectFactory(), name="ci")
    with pytest.raises(ApplicationError, match="belongs to one project"):
        binding_set(role=Role.objects.get(name="viewer"), project=shop, environments="all", actor=owner, user=account)


def test_the_same_binding_is_made_once(shop, owner):
    values = {"role": Role.objects.get(name="viewer"), "project": shop, "environments": "dev", "actor": owner}
    person = UserFactory()
    assert binding_set(**values, user=person) == binding_set(**values, user=person)
