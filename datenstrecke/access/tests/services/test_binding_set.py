import pytest

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.services import binding_set, role_set
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.core.exceptions import ApplicationError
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
